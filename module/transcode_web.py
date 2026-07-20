# transcode_web.py
#type: ignore
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
import shutil
import os

TRANSCODE_DIR = "/NAS/TrueNAS_Applications/Transcode/ManualUploads/"
os.makedirs(TRANSCODE_DIR, exist_ok=True)

app = FastAPI(title="Transcode File Uploader")


@app.get("/", response_class=HTMLResponse)
async def index():
    return """
    <html>
    <head>
        <title>Upload Video</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                padding: 20px;
                max-width: 900px;
                margin: auto;
            }

            .file-container {
                margin-bottom: 20px;
                width: 100%;
            }

            .file-header {
                margin-bottom: 6px;
                font-size: 15px;
            }

            .progress-percent {
                font-weight: normal;
            }

            progress {
                display: block;
                width: 100%;
                height: 20px;
            }

            .msg {
                display: block;
                margin-top: 5px;
            }

            .success {
                color: green;
            }

            .error {
                color: red;
            }

            button {
                margin-left: 10px;
            }
        </style>
    </head>
    <body>
        <h2>Upload Video(s) for Transcoding</h2>

        <input id="fileInput" type="file" multiple>
        <button onclick="uploadFiles()">Upload</button>

        <div id="uploadStatus" style="margin-top:20px;"></div>

        <script>
            function uploadFiles() {
                const files = document.getElementById('fileInput').files;
                const statusDiv = document.getElementById('uploadStatus');

                statusDiv.innerHTML = '';

                for (let i = 0; i < files.length; i++) {
                    const file = files[i];

                    const container = document.createElement('div');
                    container.className = 'file-container';

                    container.innerHTML = `
                        <div class="file-header">
                            <strong>${file.name}</strong>: <span class="progress-percent">0%</span>
                        </div>
                        <progress value="0" max="100"></progress>
                        <span class="msg"></span>
                    `;

                    statusDiv.appendChild(container);

                    const progressBar = container.querySelector('progress');
                    const percentSpan = container.querySelector('.progress-percent');
                    const msgSpan = container.querySelector('.msg');

                    const formData = new FormData();
                    formData.append('file', file);

                    const xhr = new XMLHttpRequest();
                    xhr.open("POST", "/upload");

                    xhr.upload.onprogress = function(e) {
                        if (e.lengthComputable) {
                            const percent = Math.round((e.loaded / e.total) * 100);
                            progressBar.value = percent;
                            percentSpan.textContent = percent + "%";
                        }
                    };

                    xhr.onload = function() {
                        progressBar.value = 100;
                        percentSpan.textContent = "100%";

                        if (xhr.status === 200) {
                            const data = JSON.parse(xhr.responseText);

                            if (data.success) {
                                msgSpan.textContent = "Upload complete!";
                                msgSpan.className = "msg success";
                            } else {
                                msgSpan.textContent = "Failed: " + data.error;
                                msgSpan.className = "msg error";
                            }
                        } else {
                            msgSpan.textContent = "Server error: " + xhr.status;
                            msgSpan.className = "msg error";
                        }
                    };

                    xhr.onerror = function() {
                        msgSpan.textContent = "Upload error or cancelled!";
                        msgSpan.className = "msg error";
                    };

                    xhr.send(formData);
                }
            }
        </script>
    </body>
    </html>
    """


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    out_path = os.path.join(TRANSCODE_DIR, file.filename)

    try:
        # Write upload to disk
        with open(out_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        return JSONResponse({
            "success": True,
            "filename": file.filename
        })

    except Exception as e:
        # Clean up partial files if something goes wrong
        if os.path.exists(out_path):
            os.remove(out_path)

        return JSONResponse({
            "success": False,
            "error": str(e)
        })