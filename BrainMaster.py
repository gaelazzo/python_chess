import requests
import json_helper
import os
import LearningBase
from datetime import datetime
from dataclasses import dataclass,fields
from typing import Optional, Union,List,Dict, Tuple, Iterator, Any
import json
from config import config, save_config
import sys

def get_base_path():
    """Return the path of the folder where the executable or the script is located"""
    if getattr(sys, 'frozen', False):  # If it is a PyInstaller executable
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

BASE_PATH = get_base_path()
DATA_FOLDER = os.path.join(BASE_PATH, "data")

# Name of the configuration file


# URL of your Flask service
#base_url = 'http://localhost:5000/api/'
#id_student = 'gaetano.lazzo'


# --- Authentication -------------------------------------------------------
# When the server runs with require_auth on, the student endpoints need the
# X-Student-Id / X-Api-Key headers (the key of this device, from Log in),
# and the authoring endpoints need X-Admin-Token (only the maintainer has it).
# When the server runs open (private/LAN) these headers are simply ignored.

def _student_headers() -> Dict[str, str]:
    """Auth headers for the student endpoints (empty until registered)."""
    headers: Dict[str, str] = {}
    sid = getattr(config, "id_student", "")
    key = getattr(config, "api_key", "")
    if sid:
        headers["X-Student-Id"] = sid
    if key:
        headers["X-Api-Key"] = key
    return headers


def _admin_headers() -> Dict[str, str]:
    """Auth header for the authoring endpoints. Only the maintainer has an
    admin_token configured; ordinary users send nothing (and cannot author)."""
    token = getattr(config, "admin_token", "")
    return {"X-Admin-Token": token} if token else {}


# The key of the desktop program for BrainMaster (X-App-Key). It comes with the
# installed program, never from the public repository: the release build
# (.github/workflows/release.yml) writes it from the repository secret
# BRAINMASTER_DESKTOP_KEY into this file, which chessMain.spec bundles; on a
# developer's PC the file sits next to chessMain.py (it is in .gitignore). It is
# the desktop's own key, not the site's: BrainMaster can disable it alone.
DESKTOP_KEY_FILE = "brainmaster_key.txt"
_desktop_key: Optional[str] = None


def desktop_key() -> str:
    """The desktop's key, read once: next to the program (a key put there by
    hand wins), else inside the bundle. Empty when there is none."""
    global _desktop_key
    if _desktop_key is None:
        _desktop_key = ""
        folders = [BASE_PATH] + ([getattr(sys, "_MEIPASS")] if hasattr(sys, "_MEIPASS") else [])
        for folder in folders:
            path = os.path.join(folder, DESKTOP_KEY_FILE)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    _desktop_key = f.read().strip()
                break
    return _desktop_key


def _app_headers(headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The headers of a call of the desktop, with X-App-Key added when the
    program has its key: a server with require_auth on wants it on every call,
    register and list_courses included. No key = nothing added, as before. The
    web does not go through here: it builds its own calls (web/py/lezioni.py)."""
    out = dict(headers or {})
    key = desktop_key()
    if key:
        out["X-App-Key"] = key
    return out


# --- The student's account (BrainMaster task 25478) --------------------------
# A student registers once with email, names, date and place of birth and a
# password; BrainMaster mails a link, and the account works after the link is
# opened. Then Log in gives the key of this device (id_student + api_key, kept in
# config.json with the email); the password is never kept. The web page uses the
# same checks and messages (web/py/lezioni.py), with the browser's fetch.

MIN_PASSWORD = 8


def logged_in() -> bool:
    """True when this device holds the key of a student (Log in done)."""
    return bool(getattr(config, "id_student", "") and getattr(config, "api_key", ""))


def registration_body(email: str, first_name: str, last_name: str, birth_date: str, birth_place: str,
                      password: str, repeated: str) -> Dict[str, str]:
    """The body of the registration, checked here first: the same rules as
    BrainMaster, so that a mistake is told at once. ValueError says what is wrong."""
    fields = {"email": (email or "").strip(), "first_name": (first_name or "").strip(),
              "last_name": (last_name or "").strip(), "birth_date": (birth_date or "").strip(),
              "birth_place": (birth_place or "").strip()}
    names = {"email": "the email", "first_name": "the first name", "last_name": "the last name",
             "birth_date": "the date of birth", "birth_place": "the place of birth"}
    for key, value in fields.items():
        if not value:
            raise ValueError(f"Write {names[key]}")
    if "@" not in fields["email"] or "." not in fields["email"].split("@")[-1]:
        raise ValueError("The email is not an email address")
    try:
        born = datetime.strptime(fields["birth_date"], "%Y-%m-%d")
    except ValueError:
        raise ValueError("Write the date of birth as year-month-day, for example 2001-04-05")
    if born > datetime.now() or born.year < 1900:
        raise ValueError("The date of birth is not right")
    if len(password or "") < MIN_PASSWORD:
        raise ValueError(f"The password needs at least {MIN_PASSWORD} characters")
    if password != repeated:
        raise ValueError("The two passwords are not the same")
    return dict(fields, password=password)


def _error_text(body: Any) -> str:
    return body.get("error", "") if isinstance(body, dict) else ""


def registration_answer(status: int, body: Any, email: str) -> Tuple[bool, str]:
    """What the registration answer means for the student: (done, message)."""
    if status == 200:
        if isinstance(body, dict) and body.get("mail_sent") is False:
            return True, (f"Registered as {email.strip()}. This BrainMaster sends no mail yet: whoever runs it "
                          "finds the link to confirm in its log. Then Log in.")
        return True, (f"Registered. BrainMaster sent a mail to {email.strip()}: open its link to confirm "
                      "(it works for 48 hours), then Log in.")
    if status == 409:
        return False, "This email is already registered: Log in"
    if status == 429:
        return False, "Too many registrations from here: try again later"
    return False, f"BrainMaster did not register you: {_error_text(body) or status}"


def login_answer(status: int, body: Any, email: str) -> Tuple[bool, str]:
    """What the login answer means: (done, message). On success the key of this
    device, the student and the email go into the configuration (not saved here)."""
    if status == 200 and isinstance(body, dict) and body.get("id_student") and body.get("api_key"):
        config.id_student = body["id_student"]
        config.api_key = body["api_key"]
        config.student_email = email.strip().lower()
        return True, f"Logged in as {config.student_email}"
    if status == 401:
        return False, "Wrong email or password"
    if status == 403:
        text = _error_text(body)
        if "confirm" in text:
            return False, "The email is not confirmed yet: open the link of the mail BrainMaster sent"
        return False, "This account is disabled: ask whoever runs BrainMaster"
    if status == 429:
        return False, "Too many tries: wait a minute and try again"
    return False, f"BrainMaster did not let you in: {_error_text(body) or status}"


def forget_login() -> None:
    """Log out: the key of this device is forgotten (not saved here)."""
    config.id_student = ""
    config.api_key = ""
    config.student_email = ""


def _no_service() -> Optional[str]:
    if not getattr(config, "base_url", ""):
        return "The BrainMaster address is not set (Setup)"
    return None


def register(email: str, first_name: str, last_name: str, birth_date: str, birth_place: str,
             password: str, repeated: str) -> Tuple[bool, str]:
    """Register on BrainMaster (free). (done, message for the student)."""
    try:
        body = registration_body(email, first_name, last_name, birth_date, birth_place, password, repeated)
    except ValueError as e:
        return False, str(e)
    missing = _no_service()
    if missing:
        return False, missing
    try:
        response = requests.post(f"{config.base_url}register", json=body, headers=_app_headers(), timeout=20)
    except Exception:
        return False, "BrainMaster does not answer: check the address in Setup and try again"
    try:
        answer = response.json()
    except ValueError:
        answer = None
    return registration_answer(response.status_code, answer, email)


def login(email: str, password: str) -> Tuple[bool, str]:
    """Log in with email and password: the key of this device goes into config.json."""
    if not (email or "").strip() or not password:
        return False, "Write the email and the password"
    missing = _no_service()
    if missing:
        return False, missing
    try:
        response = requests.post(f"{config.base_url}login", json={"email": email.strip(), "password": password},
                                 headers=_app_headers(), timeout=20)
    except Exception:
        return False, "BrainMaster does not answer: check the address in Setup and try again"
    try:
        answer = response.json()
    except ValueError:
        answer = None
    done, message = login_answer(response.status_code, answer, email)
    if done:
        save_config()
    return done, message


def logout() -> None:
    forget_login()
    save_config()


def create_course(id_course:str):
    '''
    Create a course in the Brain Master service.
    Args:
        id_course(str): unique identifier for the course, e.g. 'openings', 'C42_white', etc.
    '''
    url = f"{config.base_url}create_course"
    payload = {
            'id_course': id_course,
            'description': 'Chess course'
        }


    try:
        response = requests.post(url, json=payload, headers=_app_headers(_admin_headers()))

        # Check the result
        if response.status_code == 200:
            print('Course created successfully!')
            #print('Response:', response.json())  # If you return a JSON from the backend
        else:
            print('Error:', response.status_code, response.text)
    except Exception as e:
        print('Error in request:', str(e))

def create_lesson(id_lesson:str, id_course:str, title:str, description:str):
    '''
    Create a lesson in the Brain Master service.
    Args:
        id_lesson(str): unique identifier for the lesson, e.g. 'C44_black', 'C42_white', etc.
        id_course(str): unique identifier for the course
        title(str): title of the lesson
        description(str): description of the lesson
    '''
    url = f'{config.base_url}create_lesson'
    payload = {
        'id_lesson': id_lesson,
        'id_course': id_course,
        'title': title,
        'description': description
    }

    try:
        response = requests.post(url, json=payload, headers=_app_headers(_admin_headers()))

        # Check the result
        if response.status_code == 200:
            print(f'Lesson {id_lesson} created successfully!')
            #print('Response:', response.json())  # If you return a JSON from the backend
        else:
            print('Error:', response.status_code, response.text)
    except Exception as e:
        print('Error in request:', str(e))

def add_question(id_course:str, id_test:str, id_lesson:str, id_question:str,
                        lesson_name:str, lesson_descr:str,
                        question:str, explanation:str, rightAnswer:str):
    url = f'{config.base_url}add_question_OpenAnswer'
    payload = {
        'id_course': id_course,
        'id_test': id_test,
        'id_lesson': id_lesson,
        'id_question': id_question,
        'lesson_name': lesson_name,
        'lesson_description': lesson_descr,
        'question': question,
        'explanation': explanation,
        'rightAnswer': rightAnswer
    }

    try:
        response = requests.post(url, json=payload, headers=_app_headers(_admin_headers()))

        # Check the result
        if response.status_code == 200:
            print(f'Question {id_question} {id_lesson} created successfully!')
            #print('Response:', response.json())  # If you return a JSON from the backend
        else:
            print('Error:', response.status_code, response.text)
    except Exception as e:
        print('Error in request:', str(e))

def unlock_lesson(id_course:str, id_student:str, id_lesson:str)->bool:
    '''
        Unlock a lesson for a student
        Args:
            id_course(str)  key of the mdl_course table
            id_student(str) key of the mdl_user table
            id_lesson(str)  key of the mdl_course_modules table
    '''
    url = f'{config.base_url}unlock_lesson'
    payload = {
        'id_lesson': id_lesson,
        'id_student': id_student,
        'id_course': id_course
    }

    try:
        response = requests.post(url, json=payload, headers=_app_headers(_student_headers()))

        # Check the result
        if response.status_code == 200:
            result = response.json()
            return result
        else:
            print('Error:', response.status_code, response.text)
            return False
    except Exception as e:
        print('Error in request:', str(e))
        return False

@dataclass
class AnswerData:
    adate:datetime    # when the question was asked
    id_question:str
    result:int
    timeElapsed:int
    notesTime:int

    def to_dict(self):
         return {
            "adate": self.adate.isoformat() ,
            "id_question": self.id_question ,
            "result": self.result ,
            "timeElapsed": self.timeElapsed ,
            "notesTime": self.notesTime
        }

@dataclass
class QuestionData:
    id_question:str
    id_test:str
    id_type: int
    explanation: str
    question:str
    rightAnswer:str


    @classmethod
    def from_dict(cls, data: dict[str,Any]) -> "QuestionData":
        # Explicitly convert the data
        return cls(
            id_question=data['id_question'],
            id_test=data['id_test'],
            id_type=data['id_type'],
            explanation=data['explanation'],
            question=data['question'],
            rightAnswer=data['rightAnswer'],
        )


def ask_for_quiz(id_course:str, id_student:str):
    '''
    Ask the Brain Master to suggest a quiz for a student in a course.
    Args:
        id_course(str): unique identifier for the course, e.g. 'openings', 'C42_white', etc.
        id_student(str): unique identifier for the student, e.g. 'gaetano.lazzo'
    Returns:
        A dictionary with the suggested quiz, containing:
               {"action":action.value,
                "description":Submitter.get_action_description(action),
                "questions": Submitter.get_test(id_course, id_student, action)
                }

    '''
    url = f'{config.base_url}suggest_action'
    # The data you want to send to the service
    payload = {
        'id_course': id_course,
        'id_student': id_student
    }

    try:
        response = requests.post(url, json=payload, headers=_app_headers(_student_headers()))

        # Check the result
        if response.status_code in (200, 400):
            try:
                res = response.json()
            except ValueError:
                res = None
            # No suggestion is a valid outcome, not a failure: the service replies
            # 400 {"error": "No suggestion available ..."} when the student has no
            # data in the course yet, and 200 {"error": ...} from suggest_test.
            # Return it so the caller can tell it apart from a real service
            # error (which yields None below).
            if isinstance(res, dict) and "error" in res and (
                    response.status_code == 200 or str(res["error"]).startswith("No suggestion")):
                print('No suggestion available:', res["error"])
                return res
            if response.status_code == 200 and isinstance(res, dict):
                print(f'Quiz received: {res["action"]} {res["description"]}')
                return res
        print('Error:', response.status_code, response.text)
    except Exception as e:
        print('Error in request:', str(e))


def give_answers(id_course:str, action:int, answers:List[AnswerData]):
    '''
    Send answer to the Brain Master to train it
    Args:
        id_course(str): unique identifier for the course, e.g. 'openings', 'C42_white', etc.
        id_student(str): unique identifier for the student, e.g. 'gaetano.lazzo'
        action(int): action taken by the student
        answers(List[AnswerData]): list of answers given by the student
    '''
    url = f'{config.base_url}give_answers'

    # The data you want to send to the service
    payload = {
        'id_course': id_course,
        'id_student': config.id_student,
        'action': action,
        'answers': [a.to_dict() for a in  answers]
    }

    try:
        response = requests.post(url, json=payload, headers=_app_headers(_student_headers()))

        # Check the result
        if response.status_code == 200:
            print('Data sent successfully.')
            return response.json()
        else:
            print('Error:', response.status_code, response.text)
    except Exception as e:
        print('Error in request:', str(e))

def add_all_lessons(learnBase:str):
    '''
        Add all lessons for a given learning base to the Brain Master.
        Args:
            learnBase(str): unique identifier for the learning base, e.g. 'openings', 'C42_white', etc.
    '''
    quizNames = json_helper.read_struct(os.path.join(DATA_FOLDER,f"lessons_{learnBase}.json"))
    lessons = set()
    for idtest, idlesson in quizNames.items():
        if idlesson in lessons:
            continue
        lessons.add(idlesson)
        id_brainMasterLesson = f'{learnBase}{idlesson}'
        create_lesson(id_brainMasterLesson, learnBase, idlesson, idlesson)






def add_all_questions(learnBase:str):
    '''
        Add all questions for a given learning base to the Brain Master.
        Args:
            learnBase(str): unique identifier for the learning base, e.g. 'openings', 'C42_white', etc.
    '''

    quizNames = json_helper.read_struct(os.path.join(DATA_FOLDER,f"lessons_{learnBase}.json"))
    base = LearningBase.learningBases[learnBase]
    for pos in base.positions:
        position = base.positions[pos]
        id_test = f'{learnBase}-{position.idquiz}'
        idlesson = quizNames[str(position.idquiz)]
        id_brainMasterLesson = f'{learnBase}{idlesson}'
        add_question(learnBase, id_test, id_brainMasterLesson, str(position.zobrist),
                        idlesson, idlesson,
                        position.moves, 'no', position.ok)


def list_courses() -> List[str]:
    '''
    List all courses in the Brain Master service.
    Returns:
        A list of course identifiers.
    '''
    url = f'{config.base_url}list_courses'

    try:
        response = requests.get(url, headers=_app_headers())

        # Check the result
        if response.status_code == 200:
            res = response.json()
            return res
        else:
            print('Error:', response.status_code, response.text)
            return []
    except Exception as e:
        print('Error in request:', str(e))
        return []

def unlock_new_lesson(id_course:str)->str:
    '''
    Unlock a new lesson for a student in a course.
    Args:
        id_course(str): unique identifier for the course, e.g. 'openings', 'C42_white', etc.
    '''
    url = f'{config.base_url}suggest_new_lesson'
    payload = {
        'id_course': id_course,
        'id_student': config.id_student
    }

    try:
        response = requests.post(url, json=payload, headers=_app_headers(_student_headers()))

        # Check the result
        if response.status_code == 200:
            res = response.json()["result"]
            if not res: return False
            print('New lesson to unlock')
        else:
            print('Error:', response.status_code, response.text)
            return None
    except Exception as e:
        print('Error in request:', str(e))
        return None

    lessons_file = os.path.join(DATA_FOLDER, f"lessons_{id_course}.json")
    if not os.path.exists(lessons_file):
        # The lessons of a course are known only where the course was created
        # (Create a BrainMaster course): elsewhere there is nothing to unlock.
        print(f"Course: {id_course} has no {os.path.basename(lessons_file)} here: no lesson to unlock")
        return None

    lesson_unlocks:Dict[str,datetime] = {}
    fname =os.path.join(DATA_FOLDER,f'unlock_{id_course}.json')

    if os.path.exists(fname):
        lesson_unlocks = json_helper.read_struct(fname)

    quizNames = json_helper.read_struct(lessons_file)

    for idtest, idlesson in quizNames.items():
        if idlesson in lesson_unlocks:
            continue
        id_brainMasterLesson:str = f'{id_course}{idlesson}'
        print(f"Course: {id_course} Unlocking lesson {id_brainMasterLesson}")
        if unlock_lesson(id_course, config.id_student, id_brainMasterLesson):
            print(f"Course: {id_course} lesson {id_brainMasterLesson} unlocked")
            lesson_unlocks[idlesson]= datetime.now()
            json_helper.write_struct(fname, lesson_unlocks)
            return idlesson
        else:
            print(f"Course: {id_course} lesson {idlesson} was not unlocked")
            return None

    print(f"No lesson to unlock in course {id_course}")
    return None

def add_to_BrainMaster(id_course:str):
    '''
    Add a course to the Brain Master
    '''
    create_course(id_course)
    add_all_lessons(id_course)
    add_all_questions(id_course)
    print(f"Course: {id_course} registered")

if __name__ == "__main__":
    '''
        Main function to add all courses, lessons, and questions to the Brain Master.
    '''
    for id_course in LearningBase.learningBases:
        create_course(id_course)
        add_all_lessons(id_course)
        add_all_questions(id_course)
