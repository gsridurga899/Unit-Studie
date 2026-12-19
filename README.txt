UNIT STUDIE PLUS - RUN GUIDE

REQUIREMENTS
- Python 3.10 or later
- VS Code (optional)
- Internet is needed only to load the Google Fonts in the design. The app itself runs locally.

WINDOWS
1. Extract Unit_Studie_Plus.zip.
2. Open the extracted folder in VS Code.
3. Open Terminal > New Terminal.
4. Run:
   py -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   py app.py
5. Open http://127.0.0.1:5000

MAC / LINUX
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   python3 app.py

DEMO FACULTY LOGIN
Faculty ID: FAC001
Email: faculty@unitstudie.com
Password: Faculty@123

FEATURES
- Responsive redesigned homepage and resource dashboard
- Faculty login and notes upload
- Student course/department/regulation/semester/subject filtering
- Unit-wise resource detail and downloads
- AI Study Lab: extractive summary, keyword-based question answering,
  and automatically generated fill-in-the-blank quiz
- Quiz score history and download history

IMPORTANT ACCURACY NOTE
The AI Study Lab in this ready-to-run version uses lightweight local text-processing
algorithms. It does NOT call a large language model or provide human-level AI answers.
It works from selectable text extracted from uploaded PDFs or TXT files. Scanned/image-only
PDFs may not work unless OCR is added. For a production AIML project, you can later
connect a language model API and add authentication, CSRF protection, deployment security,
and proper student accounts.

DATA
SQLite database and uploaded files are created automatically in this folder.
To reset the demo database, stop the server and delete unit_studie.db.
Keep a copy of uploads if you want to preserve uploaded notes.
