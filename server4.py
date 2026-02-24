import socket
import os
import threading
import time
import cv2
import numpy as np

UID_PORT = 5050
MJPEG_PORT = 8080
BASE_DIR = os.path.expanduser("~/optic-pi/student_data4")

os.makedirs(BASE_DIR, exist_ok=True)
latest_uid = None
lock = threading.Lock()

def save_images_from_stream(uid):
    folder = os.path.join(BASE_DIR, uid)
    os.makedirs(folder, exist_ok=True)
    print(f"[IMAGE_CAPTURE] Saving 30 images for UID: {uid}")

    count = 0
    buffer = b""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("0.0.0.0", MJPEG_PORT))
            s.listen(1)
            conn, addr = s.accept()
            print(f"[STREAM] MJPEG stream connected from {addr}")

            while count < 30:
                data = conn.recv(4096)
                if not data:
                    break
                buffer += data
                while b"--frame--" in buffer:
                    frame_data, buffer = buffer.split(b"--frame--", 1)
                    # Save frame
                    img_path = os.path.join(folder, f"{count}.jpg")
                    with open(img_path, "wb") as f:
                        f.write(frame_data)
                    print(f"[SAVED] {count + 1}/30")

                    # If you want to decode and do further processing (optional)
                    # np_frame = np.frombuffer(frame_data, np.uint8)
                    # frame = cv2.imdecode(np_frame, cv2.IMREAD_COLOR)

                    count += 1
                    time.sleep(0.333)
                    if count >= 30:
                        break

            conn.close()
    except Exception as e:
        print(f"[ERROR] during image capture: {e}")
    finally:
        # cv2.destroyAllWindows()  ← REMOVE or COMMENT this
        print("[DONE] 30 images saved and preview closed.")


def uid_server():
    global latest_uid
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("0.0.0.0", UID_PORT))
        s.listen()
        print(f"[UID LISTENER] Running on port {UID_PORT}")
        while True:
            conn, addr = s.accept()
            uid = conn.recv(1024).decode().strip()
            conn.close()
            if uid:
                folder_path = os.path.join(BASE_DIR, uid)
                with lock:
                    if not os.path.exists(folder_path):
                        print(f"[NEW UID] {uid}")
                        latest_uid = uid
                        threading.Thread(target=save_images_from_stream, args=(uid,), daemon=True).start()
                    else:
                        print(f"[EXISTS] UID {uid} already registered.")

if __name__ == "__main__":
    print("[SERVER STARTED]")
    try:
        uid_server()
    except KeyboardInterrupt:
        print("[SERVER INTERRUPTED]")
