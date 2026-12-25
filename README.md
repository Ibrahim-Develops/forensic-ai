# Forensic AI

An investigator types what a witness remembers of a face. The system finds the facial features in the text, asks for what is missing, and draws four pencil sketches. Single features can then be corrected ("make the nose thinner") while the rest of the face stays the same. Every version is kept, versions can be compared, and the final sketch goes into a PDF report.

> A sketch supports an investigation. It is not proof of identity. The notice "AI-generated sketch for investigative support only; not proof of identity" is on every picture and every report page.

Final year project, BSCS 2023–2027, Department of CS & IT, CUVAS Bahawalpur. The full title is "Forensic AI: An AI-Powered Prompt-Driven Forensic Facial Sketch Generation". The requirements are in [docs/SRS_Forensic_AI_Sketch_FYP.pdf](docs/SRS_Forensic_AI_Sketch_FYP.pdf).

## Start it

1. Double-click **start.bat**. The browser opens http://127.0.0.1:8000 after a few seconds.
2. Sign in as the administrator. The email and the first password are in the file `.env` (`ADMIN_EMAIL` and `ADMIN_PASSWORD`). The system asks for a new password straight away.
3. Open **Administration** and create an investigator. You get a temporary password to hand over.
4. Sign out and sign in as the investigator. Administrators can look at cases but not change them.

Close it with Ctrl+C in the black window, and answer Y when Windows asks about the batch job. That also stops the database.

**To get a finished example case**, leave the system running and run this in the project folder. It takes about 5 minutes on a 4 GB card and makes four sketches, two refinements, a final version and a report for an invented witness. It is also a quick test of a new installation.

```powershell
D:\ForensicAI-runtime\venv\Scripts\python.exe scripts\example_case.py
```

Then sign in with `EXAMPLE_EMAIL` and `EXAMPLE_PASSWORD` from `.env`.

## Draw a first sketch

| Step | What you do |
| --- | --- |
| New case | Case number, title and date |
| Description | Type the witness's words, or fill in the guided form. Understood words are marked yellow, and the outline on the right shows what is still unknown |
| Attributes | Correct anything that was misunderstood, then press **Draw sketches** |
| Sketches | Four variants appear one by one. Press **Refine** on the closest one |
| Refine | Choose the feature that is wrong and write the change, or paint over the area. The new version appears next to the old one |
| Compare | Put versions side by side. Differences are marked. Press **Mark as final** |
| Report | Create the PDF and download it |

"Left" and "right" always mean the person's own left and right, which is mirrored on the picture.

## Install it on another computer

You need Windows 10 or 11, Python 3.11, about 15 GB of free space and an NVIDIA graphics card. 8 GB of graphics memory is recommended. 4 GB works but is slower. Node.js 22.22 or newer is only needed if the folder `frontend\dist` is missing, for example after downloading the project from GitHub.

1. Copy the project folder without `data` and `.env`. Both belong to one installation and hold case data and passwords.
2. Run **setup.bat**. It creates `.env` with new random passwords, installs the Python packages and downloads the AI models (about 5 GB). `setup.bat --runtime D:\ForensicAI-runtime` puts these large files on another drive.
3. Run **start.bat**.

Setup can be run again at any time. It only adds what is missing. PostgreSQL is installed with the Python packages, so no separate database is needed.

### Let other computers connect

Set `HOST=0.0.0.0` in `.env` and start with `start.bat https`. The system refuses to send passwords to other computers without encryption. It makes its own certificate, so browsers show a warning the first time. For real use, put a proper certificate in `SSL_CERTFILE` and `SSL_KEYFILE`.

## What is where

| Folder or file | Content |
| --- | --- |
| `backend/app/nlp` | Understanding the text: word lists, spaCy rules, refinement instructions |
| `backend/app/services` | Prompt building, the face outline, the job queue, reports, backups |
| `backend/app/worker` | The GPU worker: Stable Diffusion, the areas that may change, finishing |
| `backend/app/routers` | The web API. An interactive list is at http://127.0.0.1:8000/docs while the system runs |
| `backend/tests` | Automatic tests |
| `frontend/src` | The web interface (React, TypeScript, Tailwind CSS) |
| `evaluation` | 75 labelled descriptions, the script that measures the extraction, and the sketches for people to rate |
| `scripts` | Setup, start, backups, password reset and the example case |
| `docs` | The SRS, the requirement table and the evaluation |
| `data` | The database, sketches, reports, backups and logs of this installation |
| `.env` | Settings and passwords of this installation. Never share it |

The Python environment and the AI models are outside the project, in the folder `RUNTIME_DIR` from `.env`. On this computer that is `D:\ForensicAI-runtime`.

## Test it

Run these in the `backend` folder. Replace the first part with your own `RUNTIME_DIR`.

```powershell
D:\ForensicAI-runtime\venv\Scripts\python.exe -m pytest tests
```

The tests use their own database and a stand-in for the image model, and take about a minute. Add `--gpu` to also draw with the real model, which takes several minutes.

```powershell
D:\ForensicAI-runtime\venv\Scripts\python.exe ..\evaluation\evaluate_extraction.py
```

This measures the attribute extraction. [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) shows which test belongs to which requirement, and [docs/EVALUATION.md](docs/EVALUATION.md) what has been measured and what still has to be rated by people.

## Backups

The database is saved every day to `data\backups`, and the last 14 backups are kept. `restore_backup.bat` lists them, and `restore_backup.bat 2026-12-11` goes back to that day. Sketches and reports are ordinary files in `data\storage`, so copy that folder to a safe place as well.

## If something does not work

| What you see | What to do |
| --- | --- |
| "Port 8000 is already in use" | Forensic AI is already running. Open the address in the browser, or change `PORT` in `.env` |
| Sketches stay in the queue | Look at **Administration**, **Image model**. If the drawing program is not running, read `data\logs\worker.log` |
| "The graphics card ran out of memory" | Close games and other programs that use the graphics card, or choose 512 × 512 pictures |
| Drawing takes much longer than usual | Connect the laptop to its charger. On battery, Windows slows the graphics card down |
| Black squares in a report | Reports can only show Latin letters. Write case titles and notes in English |
| Administrator password lost | Run `D:\ForensicAI-runtime\venv\Scripts\python.exe scripts\reset_admin_password.py` in the project folder. It shows a temporary password |

## Licences

The pretrained models are [DreamShaper 8](https://huggingface.co/Lykon/dreamshaper-8) and [Stable Diffusion 1.5](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5) (CreativeML Open RAIL-M) and [ControlNet 1.1 Scribble](https://huggingface.co/lllyasviel/control_v11p_sd15_scribble) (OpenRAIL). These licences forbid certain uses, for example harming people. No model was trained for this project. The typefaces Archivo and IBM Plex Mono use the SIL Open Font License.
