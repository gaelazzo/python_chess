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
# X-Student-Id / X-Api-Key headers (credentials obtained once from /register),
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


def ensure_registered() -> bool:
    """Register this installation with the BrainMaster service the first time it
    is actually needed.

    LAZY: call it only when the user enters a BrainMaster feature -- never at
    startup (most users never touch BrainMaster, and registering everyone would
    flood the server). No-op when there is no `base_url` configured or when we
    already hold credentials (id_student + api_key). On success it stores the
    generated `id_student` + `api_key` in config.json. Returns True iff usable
    credentials exist.
    """
    base_url = getattr(config, "base_url", "")
    if not base_url:
        return False
    if getattr(config, "id_student", "") and getattr(config, "api_key", ""):
        return True
    try:
        response = requests.post(f"{base_url}register", json={}, headers=_app_headers(), timeout=10)
        if response.status_code == 200:
            data = response.json()
            config.id_student = data["id_student"]
            config.api_key = data["api_key"]
            save_config()
            print(f"Registered with BrainMaster as {config.id_student}")
            return True
        print('Registration error:', response.status_code, response.text)
    except Exception as e:
        print('Registration request failed:', str(e))
    return False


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
        # (Create Course for BrainMaster): elsewhere there is nothing to unlock.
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
