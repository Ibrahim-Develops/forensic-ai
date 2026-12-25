# Evaluation

SRS 6.3 lists five measurements. Two are measured. For two others a tool is prepared, but the sketches still have to be drawn and rated by people. The usability test needs users. This file contains only numbers that were really measured.

| Measurement | Result | Status |
| --- | --- | --- |
| Extraction accuracy | F1 1.000 on the 50 labelled descriptions, 0.988 on 25 new ones | Measured |
| Generation time | 48 to 49 seconds per sketch, 198 seconds for a request with four, on a 4 GB card | Measured |
| Attribute consistency | | Tool is ready, sketches and ratings missing |
| Refinement stability | | Tool is ready, sketches and ratings missing |
| Usability (SUS) | | 10 to 15 users needed |

## Extraction accuracy

```powershell
D:\ForensicAI-runtime\venv\Scripts\python.exe evaluation\evaluate_extraction.py
D:\ForensicAI-runtime\venv\Scripts\python.exe evaluation\evaluate_extraction.py heldout_descriptions --errors
```

Every value counts separately. "Broad flat nose" has two values to find.

| Descriptions | Labels | Precision | Recall | F1 | Completely right |
| --- | --- | --- | --- | --- | --- |
| `labelled_descriptions.json`, 50 | 319 | 1.000 | 1.000 | 1.000 | 50 of 50 |
| `heldout_descriptions.json`, 25 | 128 | 0.992 | 0.984 | 0.988 | 23 of 25 |

**Quote the second line as the result.** The word lists were improved with the first 50 descriptions until no mistake was left, so a perfect score there only shows that the rules fit these texts. The other 25 were written afterwards and run once, and nothing was changed because of them.

The two mistakes are "half closed and droopy", read as narrow eyes only, and "so thick that they join", where the joined eyebrows were missed.

Two limits remain. All 75 descriptions were written and labelled for this project by the same author, so real witness statements may be harder. A fair test uses descriptions that other people write while they look at a photograph. Add them in the format of the two files and run the script with the name of the new file.

## Generation time

Measured on 11 December 2026 on a laptop with a Quadro T1000 (4 GB), connected to its charger, with DreamShaper 8, 512 × 512 pixels, 30 steps and the front-face guide: 48 to 49 seconds per sketch, with about 2.9 GB of graphics memory in use. A request for four variants took 198 seconds in the running system, including the time to load the model. With 16 steps, four variants were measured at 110 seconds and one changed feature at 28 seconds.

The 60 seconds of NFR-PERF-03 apply to an 8 GB card and could not be checked here. The page **Image model** shows the average time of every setting that has been used, so the test can be repeated on another computer without extra tools.

## Attribute consistency and refinement stability

`ratings.py draw` draws the first 30 labelled descriptions and 10 changes of one feature with the standard settings. This has not been done yet. It takes about 35 minutes on a 4 GB card, can be stopped and continued, and Forensic AI itself must not run at the same time.

```powershell
D:\ForensicAI-runtime\venv\Scripts\python.exe evaluation\ratings.py draw
```

1. Give the new folder `evaluation\ratings` to several people. They open `index.html`, answer by clicking, and save their answers as a file. Nothing is sent anywhere.
2. Copy all answer files into `evaluation\ratings`.
3. Run the command below. It prints the percentage of visible features and the mean rating from 1 to 5.

```powershell
D:\ForensicAI-runtime\venv\Scripts\python.exe evaluation\ratings.py score
```

The raters should not know how the sketches were made, and nobody from the project group should rate.

To draw the sketches again, for example after a change to the prompts, empty the folder first.

## Usability

Let 10 to 15 people who have never seen the system do the same task without help: create a case, enter a description, draw sketches, change the nose, choose a final sketch, download the report. Note how long it takes until the first sketches appear, because SRS 4.4 asks for less than 5 minutes. Then they fill in the standard System Usability Scale with its ten statements, each from 1 to 5.

The score of one person is 2.5 × (the sum of *answer − 1* for the odd statements and *5 − answer* for the even ones). The result is the average over all persons. An average of 68 is considered usual.
