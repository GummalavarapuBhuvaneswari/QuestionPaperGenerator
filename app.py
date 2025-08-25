from flask import Flask, render_template, request, redirect,session, url_for, flash
import mysql.connector
from mysql.connector import Error
import hashlib
import os
import QuestionExtraction
import json
from werkzeug.utils import secure_filename
from flask import jsonify
app = Flask(__name__)
app.secret_key = 'QuestionPaperGenerator'
UPLOAD_FOLDER = 'QuestionPaperGenerator/static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
SNAPS_FOLDER = 'QuestionPaperGenerator/static/snaps'
app.config['SNAPS_FOLDER'] = SNAPS_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf'}
# Database Configuration
db_config = {
    "host": "ThirumalaRao.mysql.pythonanywhere-services.com",
    "user": "ThirumalaRao",
    "password": "Thiru@1234#",
    "database": "ThirumalaRao$questionpapergenerator"
}
# Function to create a database connection
def cleanup_folder_contents(folder_path):
    """Deletes all files inside the specified folder after processing."""
    if os.path.exists(folder_path):
        for filename in os.listdir(folder_path):
            file_path = os.path.join(folder_path, filename)
            try:
              if os.path.isfile(file_path):
                os.remove(file_path)
            except Exception as e:
              print(f"⚠ Error deleting {file_path}: {e}")
def get_db_connection():
    try:
        return mysql.connector.connect(**db_config)
    except Error as e:
        print(f"Database Connection Error: {e}")
        return None
def get_subject_codes():
    conn = mysql.connector.connect(**db_config)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT subject_code FROM questions")
    subject_codes = [row[0] for row in cursor.fetchall()]
    conn.close()
    return subject_codes
# Fetch random questions based on user-provided count
import random

def get_questions(subject_code):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Step 1: Get all unused questions with marks 7 or 8
        fetch_query = """
        SELECT id, question, image_path
        FROM questions
        WHERE subject_code = %s AND total_marks IN (7, 8) AND is_used = FALSE
        """
        cursor.execute(fetch_query, (subject_code,))
        unused_questions = cursor.fetchall()

        if len(unused_questions) == 0:
            # Step 2: Reset is_used to FALSE for all relevant questions
            reset_query = """
            UPDATE questions
            SET is_used = FALSE
            WHERE subject_code = %s AND total_marks IN (7, 8)
            """
            cursor.execute(reset_query, (subject_code,))
            conn.commit()

            # Retry fetching after reset
            cursor.execute(fetch_query, (subject_code,))
            unused_questions = cursor.fetchall()

        # Step 3: Select up to 12 random questions (without replacement)
        sample_size = min(12, len(unused_questions))
        selected_questions = random.sample(unused_questions, sample_size)

        if selected_questions:
            selected_ids = [q['id'] for q in selected_questions]
            format_strings = ','.join(['%s'] * len(selected_ids))
            update_query = f"""
            UPDATE questions
            SET is_used = TRUE
            WHERE id IN ({format_strings})
            """
            cursor.execute(update_query, selected_ids)
            conn.commit()

    except Exception as e:
        print(f"Error retrieving questions: {e}")
        selected_questions = []
    finally:
        cursor.close()
        conn.close()
    return selected_questions
def allowed_file(filename):
    extension = filename.split(".")[-1].lower()
    return extension in ALLOWED_EXTENSIONS
def store_unprocessed_questions(pdf_path, unprocessed_questions):
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()
        # Convert list to JSON string
        questions_json = json.dumps(unprocessed_questions)
        # Insert into the database
        query = "INSERT INTO unprocessed (pdf_path, questions) VALUES (%s, %s)"
        cursor.execute(query, (pdf_path, questions_json))
        # Commit and close connection
        conn.commit()
        cursor.close()
        conn.close()
    except mysql.connector.Error as err:
        print(f"❌ MySQL Error: {err}")
@app.route('/')
def home():
    return render_template('index.html')
@app.route("/User")
def user():
    return render_template("user.html", message="", images=[], text=None)
@app.route('/Admin')
def Admin():
    admin_email = session.get('admin_email')
    if admin_email:
        db = get_db_connection()
        if db is None:
            flash("Database connection failed!", "error")
            return redirect(url_for("signup"))
        try:
            with db.cursor() as cursor:
                cursor.execute("SELECT * FROM admins WHERE email = %s", (admin_email,))
                admin = cursor.fetchone()
                if admin:
                    return render_template('adminDashboard.html',subject_codes=get_subject_codes(),message="")
                else:
                    return redirect(url_for("signin"))
        except Error as e:
            flash(f"Database error: {e}", "error")
            print(f"Database error: {e}")
        finally:
            db.close()
    return redirect(url_for("signup"))
@app.route("/signin")
def signin():
    return render_template("Admin.html")
@app.route("/signup")
def signup():
    return render_template("signup.html")
@app.route("/signupUser", methods=["POST"])
def signupUser():
    if request.method == "POST":
        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")
        hashed_password = hashlib.sha256(password.encode()).hexdigest()
        db = get_db_connection()
        if db is None:
            flash("Database connection failed!", "error")
            return redirect(url_for("signup"))
        try:
            with db.cursor() as cursor:
                # Check if email exists
                cursor.execute("SELECT * FROM admins WHERE email = %s", (email,))
                if cursor.fetchone():
                    message="Email already registered."
                    return render_template("signup.html",message=message)
                # Insert new user
                cursor.execute("INSERT INTO admins (username, email, password) VALUES (%s, %s, %s)",
                               (username, email, hashed_password))
                db.commit()
                session['admin_email'] = email
                return render_template('adminDashboard.html', subject_codes=get_subject_codes(),message="")
        except Error as e:
            flash(f"Database error: {e}", "error")
            db.rollback()
            print(f"Database error: {e}")
        finally:
            db.close()
    return redirect(url_for("Admin"))
@app.route("/loginAdmin", methods=["POST"])
def loginAdmin():
    email = request.form.get("email")
    password = request.form.get("password")
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    message=""
    db = get_db_connection()
    if db is None:
        message="Database connection failed!", "error"
    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT * FROM admins WHERE email = %s", (email,))
            admin = cursor.fetchone()
            if admin and admin[3] == hashed_password:
                return render_template("adminDashboard.html",subject_codes=get_subject_codes(),message="")
            else:
                message="email or password is incorrect"
    except Error as e:
        message=f"Database error: {e}"
    finally:
        db.close()
    return render_template("Admin.html",message=message)
@app.route("/upload_file", methods=['POST', 'GET'])
def upload_file():
    message = ""
    if request.method == "POST":
        file = request.files.get("file")
        if not file:
            return render_template('questions.html', message="No file uploaded", text=None)
        # Save file
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)
        # Extract questions
        extracted_questions,destination_path,unprocessed = QuestionExtraction.main(filepath)
        if(unprocessed=="All"):
            message="Couldnot process the pdf.upload again after some time."
        if(unprocessed):
            store_unprocessed_questions(destination_path, unprocessed)
        if not extracted_questions:
            return render_template('questions.html', message="Can't process the file.", text=None)
        db = get_db_connection()
        if db is None:
            return render_template('questions.html', message=extracted_questions, text=None)
        try:
            with db.cursor() as cursor:
                query_insert = """
                    INSERT INTO questions (subject_name, subject_code, date, yearsem, mid, question, total_marks)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                # Filter out rows where subject_code or subject_name is None
                filtered_questions = [q for q in extracted_questions if q[0] is not None and q[1] is not None]
                inserted_count = 0
                for question_data in filtered_questions:
                    cursor.execute(query_insert, question_data)
                    inserted_count += 1
                db.commit()
                if(len(filtered_questions)==0):
                    message="could not extract the Subject code and subject name"
                else:
                    message = f"Inserted {inserted_count} questions successfully."
        except Error as e:
            message = f"Database error: {e}"
        finally:
            db.close()
        cleanup_folder_contents('extracted_images')
        return render_template('questions.html', message=message, text=extracted_questions)
    return render_template('questions.html', message=message, text=None)
@app.route('/display')
def display():
    images = [f for f in os.listdir(UPLOAD_FOLDER) if allowed_file(f)]
    return render_template("user.html", images=images, text=None)
@app.route("/generate_external_question_paper", methods=["POST", "GET"])
def generate_external_question_paper():
    if request.method == "POST":
        subject_code = request.form.get('subject_code')
        # Fetch questions from the database
        questions = get_questions(subject_code)
        if(len(questions)<12):
            message="There are less than 12 questions"
            return render_template("external_question_paper.html", subject_code=subject_code, questions=questions,message=message)
        else:
            message=""
            return render_template("external_question_paper.html", subject_code=subject_code, questions=questions,message=message)
@app.route("/generate_internal_question_paper", methods=["POST", "GET"])
def generate_internal_question_paper():
    message=""
    if request.method == "POST":
        subject_code = request.form.get('subject_code')
        # Fetch questions from the database
        questions = get_questions(subject_code)
        total_questions = len(questions)
        if(total_questions<12):
            message="There are less than 12 questions"
            highest_even = total_questions if total_questions % 2 == 0 else total_questions - 1
            questions = questions[:highest_even]
            return render_template("internal_question_paper.html", subject_code=subject_code, questions=questions,message=message)
        else:
            message=""
            return render_template("internal_question_paper.html", subject_code=subject_code, questions=questions,message=message)
    return render_template("internal_question_paper.html")
@app.route("/logout")
def logout():
    session.pop('admin_email', None)
    return redirect(url_for('Admin'))
@app.route('/upload_question', methods=['POST'])
def upload_question():
    # Extract form fields
    subject_code = request.form.get('subject_code')
    subject_name = request.form.get('subject_name')
    date = request.form.get('date')
    yearsem = request.form.get('yearsem')
    mid = request.form.get('mid')
    question = request.form.get('question')
    total_marks = request.form.get('total_marks')
    image_path = None
    if 'question_image' in request.files:
        image = request.files['question_image']
        if image and allowed_file(image.filename):
            filename = secure_filename(image.filename)
            os.makedirs(app.config['SNAPS_FOLDER'], exist_ok=True)
            image_path = os.path.join(app.config['SNAPS_FOLDER'], filename)
            image.save(image_path)
    #code to insert this into database
    db = get_db_connection()
    try:
        with db.cursor() as cursor:
            query_insert = """
                    INSERT INTO questions (subject_name, subject_code, date, yearsem, mid, question, total_marks,image_path)
                    VALUES (%s, %s, %s, %s, %s, %s, %s,%s)
                """
                # Filter out rows where subject_code or subject_name is None
            cursor.execute(query_insert,(subject_name, subject_code, date, yearsem, mid, question, total_marks,image_path))
            db.commit()
            message="Successfully Inserted Question!!"
    except Error as e:
        message = f"Database error: {e}"
    finally:
        db.close()
    return render_template("adminDashboard.html",subject_codes=get_subject_codes(),message=message)
@app.route("/display_unprocessed_files", methods=["POST", "GET"])
def display_unprocessed_files():
    db = get_db_connection()
    files=[]
    message=""
    try:
        with db.cursor() as cursor:
            cursor.execute("SELECT id,pdf_path, questions FROM unprocessed")
            results = cursor.fetchall()
            for file_id,file_path, question_numbers in results:
                if 'static/' in file_path:
                    relative_path = file_path.split('static/')[1]  # Make it usable in `url_for`
                    files.append((file_id,relative_path, question_numbers))
            cursor.close()
            db.commit()
    except Error as e:
        message = f"Database error: {e}"
    finally:
        db.close()
    return render_template("unprocessed.html",files=files,message=message)
@app.route('/delete_file', methods=['POST'])
def delete_file():
    data = request.get_json()
    file_id = data.get('file_id')
    if not file_id:
        return jsonify(success=False, message="Missing file ID.")
    db = get_db_connection()
    try:
       with db.cursor() as cursor:
            # Fetch the file path for the given file_id
            cursor.execute("SELECT pdf_path FROM unprocessed WHERE id = %s", (file_id,))
            result = cursor.fetchone()
            if not result:
                return jsonify(success=False, message="File not found in database.")
            full_path = result[0]
            if os.path.exists(full_path):
                os.remove(full_path)
            else:
                return jsonify(success=False, message="File not found on server.")
            cursor.execute("DELETE FROM unprocessed WHERE id = %s", (file_id,))
            cursor.close()
            db.commit()
            return jsonify(success=True, message=f"Deleted file with id: {file_id}")
    except Exception as e:
        return jsonify(success=False, message=str(e))
    finally:
        db.close()
@app.route('/edit_question/<int:question_id>', methods=['POST'])
def edit_question(question_id):
    question_key = f'question{question_id}'
    file_key = f'file{question_id}'
    question_text = request.form.get(question_key)
    uploaded_file = request.files.get(file_key)
    file_path = None
    message = ""
    if uploaded_file and uploaded_file.filename:
        if allowed_file(uploaded_file.filename):
            filename = secure_filename(uploaded_file.filename)
            file_path = os.path.join(app.config['SNAPS_FOLDER'], filename)
            uploaded_file.save(file_path)
        else:
            message = 'Invalid file format.'
            return jsonify({"success": False, "message": message})

    db = get_db_connection()
    try:
        with db.cursor() as cursor:
            if file_path:
                update_query = "UPDATE questions SET question = %s, image_path = %s WHERE id = %s"
                cursor.execute(update_query, (question_text, file_path, question_id))
            else:
                update_query = "UPDATE questions SET question = %s WHERE id = %s"
                cursor.execute(update_query, (question_text, question_id))
            db.commit()
            message = 'Question edited successfully!'
    except Exception as e:
        message = f"Database error: {e}"
        return jsonify({"success": False, "message": message})
    finally:
        db.close()
    # Return success message with updated data
    return jsonify({"success": True, "message": message, "updated_question": question_text,"updated_filepath":file_path})
@app.route('/delete_question/<int:question_id>', methods=['POST'])
def delete_question(question_id):
    db = get_db_connection()
    message = ""
    new_question = None

    try:
        with db.cursor() as cursor:
            # Retrieve the subject_code of the question to be deleted
            subject_code_query = "SELECT subject_code FROM questions WHERE id = %s"
            cursor.execute(subject_code_query, (question_id,))
            subject_code_result = cursor.fetchone()

            if subject_code_result:
                subject_code = subject_code_result[0]

                # Delete the question
                delete_query = "DELETE FROM questions WHERE id = %s"
                cursor.execute(delete_query, (question_id,))
                db.commit()

                # Try to fetch a new random question from the same subject
                new_question_query = """
                    SELECT id, question, image_path
                    FROM questions
                    WHERE subject_code = %s AND total_marks IN (7, 8) AND is_used = FALSE
                    LIMIT 1
                """
                cursor.execute(new_question_query, (subject_code,))
                fetched_question = cursor.fetchone()

                if fetched_question:
                    new_question = {
                        "id": fetched_question[0],
                        "question": fetched_question[1],
                        "image_path": fetched_question[2]
                    }
                    message = 'Question deleted successfully and new question generated!'
                else:
                    message = "Question deleted successfully but no replacement found."
            else:
                message = 'Subject code not found for the deleted question.'
                return jsonify({"success": False, "message": message})

    except Exception as e:
        message = f"Database error: {e}"
        return jsonify({"success": False, "message": message})
    finally:
        db.close()
    if new_question:
        return jsonify({
            "success": True,
            "message": message,
            "new_question": new_question
        })
    else:
        return jsonify({
            "success": False,
            "message": message,
        })
if __name__ == '__main__':
    app.run(debug=True)
