import warnings
import socket
import struct
import cv2
import numpy as np
import torch
from insightface.app import FaceAnalysis
from datetime import datetime
import sqlite3
import os
import csv
import pytz

#Timezone setup
india = pytz.timezone("Asia/Kolkata")

warnings.simplefilter("ignore", category=FutureWarning)

#Load SVM model and encoder
model_data = torch.load(os.path.expanduser("~/optic-pi/models/svm_model.pt"), weights_only=False)
svm_model = model_data['model']
label_encoder = model_data['encoder']

#Initialize InsightFace
face_app = FaceAnalysis(name="buffalo_l", providers=['CPUExecutionProvider'])
face_app.prepare(ctx_id=0)

#Attendance tracking
marked_students = set()

#SQLite DB setup
conn = sqlite3.connect("attendance.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    time TEXT,
    date TEXT
)
""")
conn.commit()

#CSV Setup
CSV_PATH = "attendance.csv"
if not os.path.exists(CSV_PATH):
    with open(CSV_PATH, mode='w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(["Name", "Time", "Date"])

#Set up WSL as TCP server to receive MJPEG stream
HOST = '0.0.0.0'
PORT = 8000

server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server_socket.bind((HOST, PORT))
server_socket.listen(1)

print("Waiting for Raspberry Pi connection...")
conn_sock, addr = server_socket.accept()
print(f"Connected to Raspberry Pi: {addr}")

def recv_frame(sock):
    size_data = b''
    while len(size_data) < 4:
        more = sock.recv(4 - len(size_data))
        if not more:
            return None
        size_data += more
    size = struct.unpack('>I', size_data)[0]

    frame_data = b''
    while len(frame_data) < size:
        more = sock.recv(size - len(frame_data))
        if not more:
            return None
        frame_data += more

    return cv2.imdecode(np.frombuffer(frame_data, dtype=np.uint8), cv2.IMREAD_COLOR)

while True:
    frame = recv_frame(conn_sock)
    if frame is None:
        print("Stream connection lost.")
        break

    faces = face_app.get(frame)

    for face in faces:
        emb = face.normed_embedding.reshape(1, -1)
        pred = svm_model.predict(emb)
        prob = svm_model.predict_proba(emb).max()
        name = label_encoder.inverse_transform(pred)[0]

        if prob > 0.70:
            if name not in marked_students:
                now = datetime.now(india)  #Use India timezone dynamically

                #Write to SQLite DB
                cursor.execute("INSERT INTO attendance (name, time, date) VALUES (?, ?, ?)",
                              (name, now.strftime("%H:%M:%S"), now.strftime("%Y-%m-%d")))
                conn.commit()

                #Write to CSV
                with open(CSV_PATH, mode='a', newline='') as file:
                    writer = csv.writer(file)
                    writer.writerow([name, now.strftime("%H:%M:%S"), now.strftime("%Y-%m-%d")])

                marked_students.add(name)
                print(f"Marked Present: {name}")
            else:
                print(f"Attendance already marked for: {name}")

        else:
            pass

        box = face.bbox.astype(int)
        cv2.rectangle(frame, (box[0], box[1]), (box[2], box[3]), (0, 255, 0), 2)
        cv2.putText(frame, name if prob > 0.55 else "Unauthorized", (box[0], box[1]-10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)

    # Optional: Show the frame
    # cv2.imshow("Stream", frame)
    # if cv2.waitKey(1) & 0xFF == ord('q'):
    #     break

#Cleanup
conn_sock.close()
server_socket.close()
conn.close()
