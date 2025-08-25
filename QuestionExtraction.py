import google.generativeai as genai
import PIL.Image
import os
import fitz
import json
import shutil
import time
import random
api_keys = [
    os.environ.get("MY_API_KEY1"),
    os.environ.get("MY_API_KEY2"),
    os.environ.get("MY_API_KEY3"),
    os.environ.get("MY_API_KEY4"),
    os.environ.get("MY_API_KEY5")
]
current_api_index = 0
def switch_api_key():
  global current_api_index
  current_api_index = (current_api_index + 1) % len(api_keys)
  genai.configure(api_key=api_keys[current_api_index])

model = genai.GenerativeModel("gemini-2.0-flash")
genai.configure(api_key=api_keys[current_api_index])
def handleException(func):
    def wrapper(n):
        while(1):
            retries = 0
            delay = 1
            while(retries < 5):
                try:
                  return func(n)
                except Exception as e:
                    err_str = str(e)
                    print(f"Error: {err_str}. Retrying in {delay} seconds...")
                    time.sleep(delay)
                    delay = delay * 2 + random.uniform(-1,1)
                    retries += 1
            switch_api_key()
    return wrapper
@handleException
def extract_text_from_images(image_paths):
  images = [PIL.Image.open(img) for img in image_paths]
  instruction = ("""Extract all the text from the given images representing a B.Tech question paper with the following conditions:
  1. Extract the subject name, subject code, date, year/sem, mid or sem from the question paper correctly.
  2. If the question paper contains any non-text elements like images/tables/diagrams in it, then write IMAGE_PRESENT at their corresponding place and don't extract any text in them.
  3. Don't consider handwritten texts as images and also don't extract them.
  4. If the question paper contains codes, programs, or mathematical and chemical equations/symbols, including any notations, and if any of these are written in LaTeX format, extract them in their LaTeX format correctly.
  5. Don't consider the ones in the instruction 3 as images.
  6. Ensure the formatting of the questions extracted is correct.
  7. Don't give the output in JSON format.
  """)

  text = ''
  for img in images:
    # Generate Response
    response = model.generate_content(
        contents=[instruction, img])
    text += response.text
  return text

def extract_images_from_pdf(pdf_path, output_folder="QuestionPaperGenerator/extracted_images"):
    """
    Extracts images from each page of a PDF and saves them in a folder.
    """
    # Ensure the output folder exists
    os.makedirs(output_folder, exist_ok=True)
    # Open the PDF file
    doc = fitz.open(pdf_path)
    image_paths = []
    for page_num in range(len(doc)):
        images = doc[page_num].get_images(full=True)
        if not images:
            print(f"⚠ No images found on page {page_num+1} of {pdf_path}")
        for img_index, img in enumerate(images):
            xref = img[0]
            base_image = doc.extract_image(xref)
            image_bytes = base_image["image"]
            image_ext = base_image["ext"]
            # Construct the full path to save the image
            image_filename = f"page_{page_num+1}_{img_index}.{image_ext}"
            image_path = os.path.join(output_folder, image_filename)
            # Save the extracted image
            with open(image_path, "wb") as img_file:
                img_file.write(image_bytes)
            # Store the relative path
            relative_image_path = os.path.relpath(image_path, os.getcwd())
            image_paths.append(relative_image_path)
    return image_paths

@handleException
def process_text(extracted_text):
  response = model.generate_content(
    contents = extracted_text + """\n\nYou are an expert at extracting structured information from text. Given the following text representing exam questions, your task is to extract and format the questions into a JSON structure.
      *Instructions:*
        1. **Output Format :-
          {
            "Subject_Name": "value",
            "Subject_Code": "value" - It should start with a number,
            "Date": "value",
            "Year/Sem": "value",
            "Mid": natural number or null,
            "Questions":[
              {
                "index_number": natural number,
                "question_text": "value" or null,
                "total_marks": natural number,
                "image_present": true or false,
                "parts": [
                  {
                    "part": "value",
                    "part_text": "value",
                    "marks": natural number,
                  },
                  {
                    "part": "value",
                    "part_text": "value",
                    "marks": natural number,
                  },
                  ...
                ] or null
              },
              {

              },
              ...
            ]
          }
        2. *Questions array is an array of dictionaries where each dictionary contains all the info about a particular question in the question paper and its index represents the question number of that question relative to the first question.
        3. *Based on the question number, separate each question and its sub-parts from others and organize them into their corresponding dictionary of Questions array.
        4. *Questions Array Structure:*
            * Preserve the formatting of the questions.
            * If the keyword "IMAGE_PRESENT" appears anywhere immediately following a question or a block of questions — even if it is on a separate line or at the end of the block — mark that whole question with "image_present": true. Else set it false.
            * Identify the sub parts in a question efficiently and, store the main question in the 'question_text' key and each sub part question in the 'part_text' key. 'question_text' key should not contain the text in its sub parts.
            * For each question, if it doesn't contain any parts, store the index number of dictionary in the 'question_number' key, question text in the 'question_text' key, total marks in the 'total_marks' key and it should be a natural number. Also set 'parts' key to null.
            * If a question has multiple parts, set the 'question_text' key to null and store each part into a separate dictionary of parts array within the same dictionary of Questions array with the 'part_text' key containing the question text and "part" key containing the name of that part in the question paper if given.
            * If a question has some text which is outside of all its parts and doesn't belong to any of them, store it in the 'question_text' key.
            * If each part again has multiple parts in them, store all of them in the 'part_text' key of same part of same dictionary and don't create create another dictionary.
            * Store total marks of each question in the 'total_marks' key.
            * Store marks of each part in the 'marks' key. It should be a natural number. If not given, calculate based on total_marks and marks of other parts.
            * Analyze the questions semantically and correct any spelling mistakes/formatting in the question text. Also ensure there is correct spacing between words in the questions with proper punctuations like periods, commas, etc.
            * As I will convert your output into python dictionary using json.loads, remember its rules like if it encounters 4 backslashes it will make it 2 and if it encounters 2 it will make it one. Based on this, make sure that my original text doesn't changes when converted into json.
        5. **The final output should be a valid JSON object while preserving the LaTeX format present in the questions.
  """)
  return response.text

def process_file(file_path):
    """
    Determines whether the input file is a PDF or an image.
    Extracts images accordingly and then processes them with the Gemini model.
    """
    image_paths = []
    if file_path.endswith(".pdf"):
        image_paths = extract_images_from_pdf(file_path)
    elif file_path.lower().endswith(('.jpeg', '.jpg', '.png')):
        image_paths = [file_path]  # Use the image file directly.
    else:
        raise ValueError("Unsupported file format")
    if image_paths:
        return extract_text_from_images(image_paths)

def extract_questions(jsondict):
    extracted_questions = []
    sb_name = jsondict['Subject_Name']
    sb_code = jsondict['Subject_Code']
    date = jsondict['Date']
    year_sem = jsondict['Year/Sem']
    mid = jsondict['Mid']
    unprocessed=[]
    for question in  jsondict["Questions"]:
      if not question["image_present"]:
        s = ''
        s += f'{question["question_text"]}' if question["question_text"] else ''
        marks = question["total_marks"]
        if question["parts"] is None:
          s += f"  [{question['total_marks']}M]\n"
        else:
          part_text = temp_s = ''
          for part in question["parts"]:
            part_text += part["part_text"]
            if s and part_text.replace(" ", "").lower() == s.replace(" ", "").lower():
              s = ''
            temp_s += part['part']+'. ' if part['part'] else ''
            temp_s += part["part_text"]
            temp_s += f"  [{part['marks']}M]\n\n\n" if part['marks'] else ''
          s += ('\n\n' if s else '') + temp_s
        extracted_questions.append((sb_name,sb_code,date,year_sem,mid,s,marks))
      else:
          unprocessed.append(question["index_number"])
    for i in extracted_questions:
      print(i[-2])
    return (extracted_questions,unprocessed)
# Get formatted questions
# def process_file(file_path,unprocessed_folder="unprocessed"):
#     """
#     Determines whether the input file is a PDF or an image.
#     Extracts images accordingly and then processes them with the Gemini model.
#     """
#     image_paths = []
#     if file_path.endswith(".pdf"):
#         image_paths = extract_images_from_pdf(file_path)
#     elif file_path.lower().endswith(('.jpeg', '.jpg', '.png')):
#         image_paths = [file_path]
#     if image_paths:
#         extracted_text=extract_text_from_images(image_paths)
#         json_text=process_text(extracted_text)
#         if json_text:
#             json_text=json_text=json.loads(json_text[json_text.find("{"):json_text.rfind("}")+1])
#             extracted_questions,unprocessed=extract_questions(json_text)
#             if unprocessed:
#                 # Ensure the unprocessed folder exists
#                 os.makedirs(unprocessed_folder, exist_ok=True)
#                 # Copy the file to the unprocessed folder
#                 destination_path = os.path.join(unprocessed_folder, os.path.basename(file_path))
#                 shutil.copy(file_path, destination_path)
#                 # Return the file path and unprocessed questions
#                 return (extracted_questions,destination_path, unprocessed)
#         return (extracted_questions,"",[])
def main(filepath,unprocessed_folder="QuestionPaperGenerator/static/unprocessed"):
  count = 0
  while(count<3):
    unprocessed = [0]
    extracted_temp = process_file(filepath)
    temp = process_text(extracted_temp)
    temp = temp[temp.find('{'):temp.rfind('}')+1]
    try:
      jsondict = json.loads(temp)
      extracted_questions,unprocessed=extract_questions(jsondict)
      count=4
    except:
      count+=1
  else:
    if(unprocessed):
      # Ensure the unprocessed folder exists
      os.makedirs(unprocessed_folder, exist_ok=True)
      # Copy the file to the unprocessed folder
      destination_path = os.path.join(unprocessed_folder, os.path.basename(filepath))
      shutil.copy(filepath, destination_path)
      if count==3:
         return ([],destination_path,"All")
      return (extracted_questions,destination_path,unprocessed)
    return (extracted_questions,"",[])