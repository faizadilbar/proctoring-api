# main.py - Complete Proctoring System with Alarm and Flask Integration

import cv2
import time
import datetime
import requests
import os
import sys
import threading
import numpy as np
import json

import config
from utils.face_mesh import (
    create_face_mesh,
    process_frame,
    LEFT_EYE_INDICES, RIGHT_EYE_INDICES,
    LEFT_IRIS_CENTER, RIGHT_IRIS_CENTER,
    HEAD_POSE_INDICES,
)
from utils.drawing import draw_risk_bar, draw_stats, draw_flags
from detectors.eye_aspect_ratio import compute_ear, average_ear
from detectors.gaze_estimator import estimate_gaze
from detectors.blink_counter import BlinkCounter
from detectors.head_pose import estimate_head_pose, build_camera_matrix
from risk.scorer import RiskScorer
from report import SessionReport

# Import alarm module
try:
    from alarm import ProctoringAlarm
    ALARM_AVAILABLE = True
except ImportError:
    ALARM_AVAILABLE = False
    print("[WARNING] Alarm module not found. Alarm disabled.")

# =========================================================
# API URLs
# =========================================================

QUIZ_API_URL = "http://127.0.0.1:8000/api/exam-quiz/start"
PROCTORING_API_URL = "http://127.0.0.1:8000/api"



# =========================================================
# FLASK COMMUNICATION FUNCTIONS
# =========================================================

def read_exam_data_from_flask():
    """Read exam data written by Flask server"""
    try:
        if os.path.exists('exam_session.json'):
            with open('exam_session.json', 'r') as f:
                data = json.load(f)
            
            # Check for stop signal
            if os.path.exists('exam_stop.signal'):
                print("[INFO] Stop signal received. Exiting...")
                return None
            
            # Map Flask data to expected format
            student_info = {
                "student_id": data.get("student_id", ""),
                "student_name": data.get("student_name", ""),
                "book_name": data.get("book_name", ""),
                "course_code": data.get("course_code", ""),
                "quiz_code": data.get("quiz_code", data.get("course_code", "")),
                "course_name": data.get("book_name", ""),
                "exam_date": datetime.date.today().strftime("%Y-%m-%d"),
                "start_time": datetime.datetime.now().strftime("%H:%M:%S"),
            }
            
            # Check if we have valid data
            if student_info.get('student_name'):
                return student_info
    except Exception as e:
        print(f"[ERROR] Reading exam data: {e}")
    
    return None

def write_stop_signal():
    """Write stop signal to file"""
    try:
        with open('exam_stop.signal', 'w') as f:
            f.write('stop')
        print("[INFO] Stop signal written")
    except Exception as e:
        print(f"[ERROR] Writing stop signal: {e}")

def clear_exam_data():
    """Clear exam data files"""
    try:
        if os.path.exists('exam_session.json'):
            os.remove('exam_session.json')
        if os.path.exists('exam_stop.signal'):
            os.remove('exam_stop.signal')
        print("[INFO] Exam data cleared")
    except Exception as e:
        print(f"[ERROR] Clearing exam data: {e}")


# =========================================================
# FETCH STUDENT DATA FROM API
# =========================================================

def fetch_exam_data():
    """
    Fetch student and quiz data from API.
    Maps API response to match your database schema.
    """
    try:
        print("\n[INFO] Fetching exam data from API...")
        print(f"[API] POST {QUIZ_API_URL}")
        
        response = requests.post(
            QUIZ_API_URL,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=10,
        )
        
        print(f"[API] Response Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            
            print("[INFO] Student data fetched successfully!")
            print(f"[DATA] User: {data.get('user_name', 'N/A')}")
            print(f"[DATA] Roll No: {data.get('roll_no', 'N/A')}")
            print(f"[DATA] Course: {data.get('course_name', 'N/A')}")
            print(f"[DATA] Quiz Code: {data.get('quiz_code', 'N/A')}")
            
            # Map API fields to match your database schema
            student_info = {
                "student_id": data.get("roll_no", ""),
                "student_name": data.get("user_name", ""),
                "book_name": data.get("course_name", ""),
                "course_code": data.get("quiz_code", ""),
                "quiz_code": data.get("quiz_code", ""),
                "course_name": data.get("course_name", ""),
                "exam_date": datetime.date.today().strftime("%Y-%m-%d"),
                "start_time": datetime.datetime.now().strftime("%H:%M:%S"),
            }
            
            return student_info
        
        else:
            print(f"[ERROR] API returned status {response.status_code}")
            print(f"[ERROR] Response: {response.text}")
            return None
            
    except requests.exceptions.ConnectionError:
        print("[ERROR] Cannot connect to API. Check your internet connection.")
        return None
    except requests.exceptions.Timeout:
        print("[ERROR] API request timeout.")
        return None
    except Exception as e:
        print(f"[ERROR] {str(e)}")
        return None


def wait_for_exam_data():
    """Wait for exam data from Flask"""
    print("\n[INFO] Waiting for exam data from Flutter...")
    print("[INFO] Please start exam from Flutter app")
    print("[INFO] Waiting", end="", flush=True)
    
    timeout = 60  # Wait up to 60 seconds
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        student_info = read_exam_data_from_flask()
        if student_info and student_info.get('student_name'):
            print(f"\n[INFO] Exam data received for: {student_info['student_name']}")
            return student_info
        
        # Check for stop signal
        if os.path.exists('exam_stop.signal'):
            print("\n[INFO] Stop signal received.")
            return None
        
        time.sleep(1)
        print(".", end="", flush=True)
    
    print("\n[ERROR] Timeout waiting for exam data")
    return None


# =========================================================
# START PROCTORING SESSION
# =========================================================

def start_proctoring_session(student_info):
    """Start a new proctoring session on the server."""
    try:
        print("\n[INFO] Starting proctoring session...")
        
        payload = {
            "student_id": student_info["student_id"],
            "student_name": student_info["student_name"],
            "book_name": student_info["book_name"],
            "course_code": student_info["course_code"],
            "exam_date": student_info["exam_date"],
            "start_time": student_info["start_time"],
        }
        
        print(f"[DEBUG] Sending payload to server:")
        print(f"   - student_id: {payload['student_id']}")
        print(f"   - student_name: {payload['student_name']}")
        print(f"   - book_name: {payload['book_name']}")
        print(f"   - course_code (Quiz Code): {payload['course_code']}")
        
        response = requests.post(
            f"{PROCTORING_API_URL}/exam-sessions/start",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=10,
        )
        
        if response.status_code == 201:
            session_id = response.json().get("session_id")
            print(f"[INFO] Proctoring session started successfully!")
            print(f"[INFO] Session ID: {session_id}")
            return session_id
        else:
            print(f"[WARNING] Could not start session. Running in offline mode.")
            return None
            
    except Exception as e:
        print(f"[WARNING] Session start failed: {e}")
        return None


# =========================================================
# SEND LIVE UPDATE TO SERVER
# =========================================================

def send_live_update(session_id, smooth_risk, gaze_away, head_turns, 
                     no_face, multi_face, blinks):
    """Send real-time proctoring data to server (every 5 seconds)"""
    def _post():
        try:
            payload = {
                "avg_risk_score": round(smooth_risk, 1),
                "gaze_away_count": gaze_away,
                "head_turn_count": head_turns,
                "no_face_count": no_face,
                "multiple_face_count": multi_face,
                "total_blinks": blinks,
            }
            
            requests.post(
                f"{PROCTORING_API_URL}/exam-sessions/{session_id}/live-update",
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                timeout=3,
            )
        except Exception:
            pass
    
    threading.Thread(target=_post, daemon=True).start()


# =========================================================
# END SESSION AND UPLOAD REPORT
# =========================================================

def end_proctoring_session(session_id, summary):
    """End the proctoring session and send final data"""
    try:
        response = requests.post(
            f"{PROCTORING_API_URL}/exam-sessions/{session_id}/end",
            json=summary,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=10,
        )
        
        if response.status_code == 200:
            print("[INFO] Proctoring session ended successfully.")
            return True
        else:
            print(f"[WARNING] Could not end session: {response.text}")
            return False
            
    except Exception as e:
        print(f"[WARNING] Session end failed: {e}")
        return False


def upload_report(session_id, report_path, quiz_code):
    """Upload the detailed report file to server with quiz_code"""
    try:
        with open(report_path, "rb") as report_file:
            files = {"report": (os.path.basename(report_path), report_file, "text/plain")}
            data = {"quiz_code": quiz_code}
            
            response = requests.post(
                f"{PROCTORING_API_URL}/exam-sessions/{session_id}/report",
                files=files,
                data=data,
                headers={"Accept": "application/json"},
                timeout=15,
            )
        
        if response.status_code == 200:
            print("[INFO] Report uploaded successfully!")
            return True
        else:
            print(f"[WARNING] Report upload failed: {response.text}")
            return False
            
    except Exception as e:
        print(f"[WARNING] Upload error: {e}")
        return False


# =========================================================
# HEAD POSE CALIBRATION
# =========================================================

def calibrate_head_pose(face_mesh, cam_matrix, cap):
    """Calibrate head position baseline (3 seconds)"""
    print("\n[INFO] Calibrating head pose...")
    print("[CAL] Please look straight at the camera for 3 seconds.")
    
    yaw_samples = []
    start_time = time.time()
    
    while time.time() - start_time < 3.0:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]
        
        results = process_frame(face_mesh, frame)
        
        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark
            head_yaw, _, _ = estimate_head_pose(
                landmarks, HEAD_POSE_INDICES, w, h, cam_matrix
            )
            yaw_samples.append(head_yaw)
        
        cv2.putText(
            frame,
            "CALIBRATING - Look Straight",
            (10, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2,
        )
        cv2.putText(
            frame,
            f"Time remaining: {int(3 - (time.time() - start_time))}s",
            (10, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            1,
        )
        
        cv2.imshow(config.DISPLAY_WINDOW_NAME, frame)
        cv2.waitKey(1)
    
    baseline_yaw = float(np.mean(yaw_samples)) if yaw_samples else config.HEAD_BASELINE_YAW
    print(f"[CAL] Baseline yaw angle: {baseline_yaw:.1f} degrees")
    
    return baseline_yaw


def check_stop_signal():
    """Check if stop signal exists"""
    return os.path.exists('exam_stop.signal')


# =========================================================
# MAIN EXAM FUNCTION WITH ALARM AND FLASK INTEGRATION
# =========================================================

def run_proctored_exam():
    """
    Main function that runs the complete proctored exam with ALARM and Flask integration
    """
    
    print("=" * 60)
    print("   PROCTORED EXAMINATION SYSTEM WITH ALARM")
    print("=" * 60)
    
    # Initialize alarm system
    alarm = None
    if ALARM_AVAILABLE:
        alarm = ProctoringAlarm()
        print("[INFO] Alarm system initialized")
        print("[INFO] Alarm will trigger on: Gaze away, Head turn, Multiple faces, No face")
    else:
        print("[WARNING] Alarm system not available")
    
    print("=" * 60)
    
    # =========================================
    # STEP 1: GET STUDENT DATA (API or Flask)
    # =========================================
    
    # First try API
    student_info = fetch_exam_data()
    
    # If API fails or returns empty data, try Flask
    if student_info is None or not student_info.get('student_name'):
        print("\n[INFO] API failed or returned no data. Trying Flask...")
        student_info = wait_for_exam_data()
    
    # If still no data, exit
    if student_info is None or not student_info.get('student_name'):
        print("\n[ERROR] Could not fetch exam data from any source.")
        print("[ERROR] Please:")
        print("   1. Start exam from Flutter app, OR")
        print("   2. Check API connection, OR")
        print("   3. Enter manual data")
        
        # Manual entry option
        manual = input("\nEnter manual data? (y/n): ").lower()
        if manual == 'y':
            student_info = {
                "student_id": input("Student ID: ").strip(),
                "student_name": input("Student Name: ").strip(),
                "book_name": input("Book/Course Name: ").strip(),
                "course_code": input("Quiz Code: ").strip(),
                "quiz_code": input("Quiz Code: ").strip(),
                "course_name": input("Course Name: ").strip(),
                "exam_date": datetime.date.today().strftime("%Y-%m-%d"),
                "start_time": datetime.datetime.now().strftime("%H:%M:%S"),
            }
        else:
            return
    
    # Display student information
    print("\n" + "=" * 60)
    print("   STUDENT & QUIZ INFORMATION")
    print("=" * 60)
    print(f"   Student Name  : {student_info['student_name']}")
    print(f"   Roll No       : {student_info['student_id']}")
    print(f"   Course Name   : {student_info['course_name']}")
    print(f"   QUIZ CODE     : {student_info['quiz_code']}")
    print(f"   Exam Date     : {student_info['exam_date']}")
    print(f"   Start Time    : {student_info['start_time']}")
    print("=" * 60)
    
    # Store quiz_code for later use
    quiz_code = student_info['quiz_code']
    
    print(f"\n[INFO] Quiz Code '{quiz_code}' will be stored in 'course_code' column")
    
    # =========================================
    # STEP 2: START PROCTORING SESSION
    # =========================================
    
    session_id = start_proctoring_session(student_info)
    
    if session_id:
        print(f"\n[INFO] Session active with ID: {session_id}")
    else:
        print("\n[WARNING] Running in offline mode. Data will be saved locally.")
    
    # =========================================
    # STEP 3: INITIALIZE CAMERA
    # =========================================
    
    print("\n[INFO] Initializing camera...")
    cap = cv2.VideoCapture(config.CAMERA_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
    
    if not cap.isOpened():
        print("[ERROR] Cannot access camera!")
        input("\nPress Enter to exit...")
        return
    
    print("[INFO] Camera initialized successfully!")
    
    # =========================================
    # STEP 4: INITIALIZE DETECTORS
    # =========================================
    
    print("\n[INFO] Initializing face detection models...")
    face_mesh = create_face_mesh()
    blink_counter = BlinkCounter()
    scorer = RiskScorer(ema_alpha=0.25)
    session_report = SessionReport()
    
    cam_matrix = build_camera_matrix(config.FRAME_WIDTH, config.FRAME_HEIGHT)
    
    cv2.namedWindow(config.DISPLAY_WINDOW_NAME, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(config.DISPLAY_WINDOW_NAME, config.FRAME_WIDTH, config.FRAME_HEIGHT)
    
    # =========================================
    # STEP 5: CALIBRATE HEAD POSE
    # =========================================
    
    baseline_yaw = calibrate_head_pose(face_mesh, cam_matrix, cap)
    scorer.set_baseline(baseline_yaw)
    
    # =========================================
    # STEP 6: START EXAM MONITORING WITH ALARM
    # =========================================
    
    print("\n" + "=" * 60)
    print("   EXAM STARTED - ALARM ACTIVE")
    print("=" * 60)
    print(f"[INFO] Quiz Code: {quiz_code}")
    print("[INFO] Proctoring is now active!")
    if ALARM_AVAILABLE:
        print("[INFO] ALARM will sound on cheating detection!")
    print("[INFO] Press 'Q' to stop the exam")
    print("[INFO] Keep looking at the camera")
    print("=" * 60 + "\n")
    
    # Statistics counters
    session_start = time.time()
    gaze_away_count = 0
    head_turn_count = 0
    no_face_count = 0
    multi_face_count = 0
    
    # Consecutive violation counters for alarm
    consecutive_gaze_away = 0
    consecutive_head_turn = 0
    consecutive_no_face = 0
    
    last_live_update = time.time()
    LIVE_UPDATE_INTERVAL = 5
    
    running = True
    frame_count = 0
    
    # Flags for alarm cooldown
    last_alarm_time = 0
    ALARM_COOLDOWN = 3
    
    # =========================================
    # STEP 7: MAIN PROCESSING LOOP
    # =========================================
    
    while running:
        # Check for stop signal from Flask
        if check_stop_signal():
            print("\n[INFO] Stop signal received from Flask. Ending exam...")
            running = False
            break
        
        ret, frame = cap.read()
        if not ret:
            print("[WARNING] Camera frame lost!")
            break
        
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]
        frame_count += 1
        
        # Process face mesh
        results = process_frame(face_mesh, frame)
        
        # Default values
        face_count = 0
        ear = 0.0
        gaze_yaw = 0.0
        gaze_pitch = 0.0
        looking_away = False
        head_yaw = 0.0
        head_pitch = 0.0
        
        # If face detected
        if results.multi_face_landmarks:
            face_count = len(results.multi_face_landmarks)
            landmarks = results.multi_face_landmarks[0].landmark
            
            # Reset consecutive no-face counter
            consecutive_no_face = 0
            
            # Eye aspect ratio (blink detection)
            left_ear = compute_ear(landmarks, LEFT_EYE_INDICES, w, h)
            right_ear = compute_ear(landmarks, RIGHT_EYE_INDICES, w, h)
            ear = average_ear(left_ear, right_ear)
            blink_counter.update(ear)
            
            # Gaze estimation
            gaze_yaw, gaze_pitch, looking_away = estimate_gaze(
                landmarks,
                LEFT_EYE_INDICES, RIGHT_EYE_INDICES,
                LEFT_IRIS_CENTER, RIGHT_IRIS_CENTER,
                w, h,
            )
            
            # Head pose estimation
            head_yaw, head_pitch, _ = estimate_head_pose(
                landmarks, HEAD_POSE_INDICES, w, h, cam_matrix
            )
        else:
            # No face detected - increment counter
            consecutive_no_face += 1
        
        # Detect violations
        head_turned = abs(head_yaw - baseline_yaw) > config.HEAD_YAW_THRESHOLD
        
        # Update consecutive violation counters
        if looking_away:
            consecutive_gaze_away += 1
        else:
            consecutive_gaze_away = 0
            
        if head_turned:
            consecutive_head_turn += 1
        else:
            consecutive_head_turn = 0
        
        # Update total counts
        if face_count == 0:
            no_face_count += 1
        if face_count > 1:
            multi_face_count += 1
        if looking_away:
            gaze_away_count += 1
        if head_turned:
            head_turn_count += 1
        
        # Calculate risk score
        raw_risk, smooth_risk, flags = scorer.compute(
            face_count=face_count,
            looking_away=looking_away,
            gaze_yaw=gaze_yaw,
            gaze_pitch=gaze_pitch,
            head_yaw=head_yaw,
            head_pitch=head_pitch,
            blink_anomalous=blink_counter.is_anomalous(),
            baseline_yaw=baseline_yaw,
        )
        
        # =========================================
        # ALARM TRIGGERING LOGIC
        # =========================================
        
        current_time = time.time()
        
        if ALARM_AVAILABLE and config.ALARM_ENABLED and (current_time - last_alarm_time) > ALARM_COOLDOWN:
            
            # HIGH PRIORITY: Multiple faces detected (cheating)
            if face_count > 1:
                last_alarm_time = current_time
                print(f"\n🚨🚨🚨 CHEATING ALERT! Multiple faces detected! ({face_count} people) 🚨🚨🚨")
                alarm.play_cheating_sound()
                cv2.putText(frame, "CHEATING ALERT! Multiple Faces!", (10, 150), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            
            # HIGH RISK: Continuous gaze away (> 10 frames)
            elif consecutive_gaze_away > 10:
                last_alarm_time = current_time
                risk_level = 'high' if consecutive_gaze_away > 20 else 'medium'
                violation = 'GAZE AWAY (Persistent)'
                print(f"\n🚨 ALERT! {violation} for {consecutive_gaze_away} frames!")
                alarm.trigger_alarm(risk_level, violation)
                cv2.putText(frame, f"WARNING: {violation}!", (10, 180), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            
            # HIGH RISK: Continuous head turn (> 10 frames)
            elif consecutive_head_turn > 10:
                last_alarm_time = current_time
                risk_level = 'high' if consecutive_head_turn > 20 else 'medium'
                violation = 'HEAD TURN (Persistent)'
                print(f"\n🚨 ALERT! {violation} for {consecutive_head_turn} frames!")
                alarm.trigger_alarm(risk_level, violation)
                cv2.putText(frame, f"WARNING: {violation}!", (10, 210), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            
            # MEDIUM RISK: No face detected (> 15 frames)
            elif consecutive_no_face > 15:
                last_alarm_time = current_time
                risk_level = 'medium' if consecutive_no_face > 30 else 'low'
                violation = 'FACE NOT DETECTED'
                print(f"\n⚠️ WARNING! {violation} for {consecutive_no_face} frames!")
                alarm.trigger_alarm(risk_level, violation)
                cv2.putText(frame, f"WARNING: {violation}!", (10, 240), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
            
            # LOW RISK: Brief gaze away (3-10 frames)
            elif consecutive_gaze_away >= 5:
                last_alarm_time = current_time
                print(f"\n⚠️ Warning: Looking away for {consecutive_gaze_away} frames")
                alarm.play_warning_sound()
            
            # LOW RISK: Brief head turn (3-10 frames)
            elif consecutive_head_turn >= 5:
                last_alarm_time = current_time
                print(f"\n⚠️ Warning: Head turned for {consecutive_head_turn} frames")
                alarm.play_warning_sound()
        
        # Continuous alarm for very high risk score
        if ALARM_AVAILABLE and smooth_risk >= config.CONTINUOUS_ALARM_RISK and config.ALARM_ENABLED:
            cv2.putText(frame, "!!! CONTINUOUS ALARM - HIGH RISK !!!", (10, 120), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        
        # Record statistics
        stats = {
            "face_count": face_count,
            "ear": ear,
            "blink_count": blink_counter.count,
            "blink_rate": blink_counter.blink_rate(),
            "gaze_yaw": gaze_yaw,
            "gaze_pitch": gaze_pitch,
            "head_yaw": head_yaw,
            "head_pitch": head_pitch,
            "raw_risk": raw_risk,
            "smooth_risk": smooth_risk,
        }
        
        session_report.record(time.time() - session_start, stats, flags)
        
        # Draw UI elements
        draw_risk_bar(frame, smooth_risk)
        draw_stats(frame, stats)
        draw_flags(frame, flags)
        
        # Risk color indicator
        if smooth_risk >= 70:
            risk_color = (0, 0, 255)
            risk_text = "HIGH RISK - ALARM ACTIVE!"
        elif smooth_risk >= 40:
            risk_color = (0, 165, 255)
            risk_text = "MEDIUM RISK"
        else:
            risk_color = (0, 255, 0)
            risk_text = "LOW RISK"
        
        # Display information on frame
        cv2.putText(
            frame,
            f"Quiz: {quiz_code} | Risk: {smooth_risk:.1f}% [{risk_text}]",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            risk_color,
            1,
        )
        
        # Show alarm status
        if ALARM_AVAILABLE and config.ALARM_ENABLED:
            cv2.putText(
                frame,
                "🔔 ALARM: ACTIVE",
                (10, 90),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 255),
                1,
            )
        
        cv2.putText(
            frame,
            f"Student: {student_info['student_name']} | Course: {student_info['course_name']}",
            (10, frame.shape[0] - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (200, 200, 200),
            1,
        )
        
        # Show violation counters on screen
        cv2.putText(
            frame,
            f"Gaze Away: {gaze_away_count} | Head Turns: {head_turn_count} | Blinks: {blink_counter.count}",
            (10, 55),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (200, 200, 200),
            1,
        )
        
        # Show consecutive violations
        cv2.putText(
            frame,
            f"Consecutive: Gaze={consecutive_gaze_away} Head={consecutive_head_turn} NoFace={consecutive_no_face}",
            (10, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            (200, 200, 200),
            1,
        )
        
        # Send live update to server
        if session_id and (time.time() - last_live_update) > LIVE_UPDATE_INTERVAL:
            send_live_update(
                session_id=session_id,
                smooth_risk=smooth_risk,
                gaze_away=gaze_away_count,
                head_turns=head_turn_count,
                no_face=no_face_count,
                multi_face=multi_face_count,
                blinks=blink_counter.count,
            )
            last_live_update = time.time()
        
        # Show frame
        cv2.imshow(config.DISPLAY_WINDOW_NAME, frame)
        
        # Check for exit key
        key = cv2.waitKey(30) & 0xFF
        if key == ord('q') or key == ord('Q'):
            print("\n[INFO] Exam stopped by user.")
            running = False
        elif key == 27:  # ESC key
            print("\n[INFO] Exam stopped by user.")
            running = False
        
        # Check if window was closed
        if cv2.getWindowProperty(config.DISPLAY_WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
            running = False
    
    # =========================================
    # STEP 8: CLEANUP AND REPORT
    # =========================================
    
    print("\n[INFO] Stopping camera and saving data...")
    
    cap.release()
    cv2.destroyAllWindows()
    face_mesh.close()
    
    # Calculate exam duration
    exam_duration = time.time() - session_start
    minutes = int(exam_duration // 60)
    seconds = int(exam_duration % 60)
    
    # Save local report with quiz_code in filename
    os.makedirs("reports", exist_ok=True)
    report_filename = f"reports/report_{student_info['student_id']}_{quiz_code}_{datetime.date.today()}.txt"
    session_report.save(report_filename)
    
    # Prepare summary
    summary = {
        "end_time": datetime.datetime.now().strftime("%H:%M:%S"),
        "duration_minutes": round(exam_duration / 60, 1),
        "avg_risk_score": round(session_report.avg_risk(), 1),
        "max_risk_score": round(session_report.max_risk(), 1),
        "total_blinks": blink_counter.count,
        "gaze_away_count": gaze_away_count,
        "head_turn_count": head_turn_count,
        "no_face_count": no_face_count,
        "multiple_face_count": multi_face_count,
        "quiz_code": quiz_code,
        "alarm_triggered": alarm.violation_count > 0 if alarm else False,
        "total_alarms": alarm.violation_count if alarm else 0,
    }
    
    # Determine cheating status
    if summary["avg_risk_score"] >= 70:
        cheating_status = "cheating"
    elif summary["avg_risk_score"] >= 40:
        cheating_status = "suspicious"
    else:
        cheating_status = "clean"
    
    summary["cheating_status"] = cheating_status
    
    # =========================================
    # STEP 9: DISPLAY SUMMARY
    # =========================================
    
    print("\n" + "=" * 60)
    print("   EXAM SUMMARY WITH ALARM LOG")
    print("=" * 60)
    print(f"   Student        : {student_info['student_name']}")
    print(f"   Roll No        : {student_info['student_id']}")
    print(f"   Course         : {student_info['course_name']}")
    print(f"   QUIZ CODE      : {quiz_code}")
    print(f"   Duration       : {minutes}m {seconds}s")
    print(f"   Average Risk   : {summary['avg_risk_score']}%")
    print(f"   Maximum Risk   : {summary['max_risk_score']}%")
    print(f"   Total Blinks   : {summary['total_blinks']}")
    print(f"   Gaze Away      : {summary['gaze_away_count']} times")
    print(f"   Head Turns     : {summary['head_turn_count']} times")
    print(f"   No Face        : {summary['no_face_count']} frames")
    print(f"   Multiple Faces : {summary['multiple_face_count']} frames")
    print(f"   Cheating Status: {cheating_status.upper()}")
    print("-" * 60)
    if ALARM_AVAILABLE:
        print(f"   ALARM STATISTICS:")
        print(f"   Total Alarms   : {alarm.violation_count}")
        print(f"   Alarm Active   : {config.ALARM_ENABLED}")
    print("=" * 60)
    
    print(f"\n[INFO] Report saved: {report_filename}")
    
    # =========================================
    # STEP 10: SEND TO SERVER (if session active)
    # =========================================
    
    if session_id:
        print("\n[INFO] Sending data to server...")
        
        if end_proctoring_session(session_id, summary):
            upload_report(session_id, report_filename, quiz_code)
            print("[INFO] All data synchronized with server!")
        else:
            print("[WARNING] Could not sync with server. Data saved locally.")
    
    # =========================================
    # STEP 11: CLEANUP FLASK FILES
    # =========================================
    
    clear_exam_data()
    
    print("\n[INFO] Proctoring session completed successfully!")
    input("\nPress Enter to exit...")


# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":
    run_proctored_exam()