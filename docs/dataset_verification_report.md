

\# Dataset Verification Report



\## Project

AI-Powered Traffic Flow Optimization System



\## 1. Dataset Overview



Two datasets have been collected for the project:



1\. Mendeley Vehicle Detection Dataset

2\. Highway Vehicle Surveillance Dataset (HVSD)



\## 2. Mendeley Vehicle Detection Dataset



\*\*Source:\*\* Mendeley Data  

\*\*DOI:\*\* 10.17632/msnhptzrvm.2  

\*\*Purpose:\*\* Supervised vehicle detection using YOLO.



\### Dataset Structure



\- Training images: 7,098

\- Validation images: 1,084

\- Testing images: 624

\- Total images: 8,806



Each image has a corresponding YOLO annotation file.



\### Annotation Verification



\- Total annotation files: 8,806

\- Total annotated objects: 9,183

\- Invalid annotations detected: 0

\- Class IDs found: 0, 1, 2

\- Bounding box coordinates are normalized.

\- Bounding box widths and heights are positive.



\### Class Distribution



| Class ID | Training | Validation | Testing | Total |

|---|---:|---:|---:|---:|

| 0 | 143 | 28 | 12 | 183 |

| 1 | 1,620 | 306 | 219 | 2,145 |

| 2 | 5,635 | 799 | 421 | 6,855 |

| Total | 7,398 | 1,133 | 652 | 9,183 |



\*\*Observation:\*\* The dataset has class imbalance. Class ID meanings have not yet been confirmed from authoritative metadata. Therefore, vehicle class names must not be assigned without verification.



\## 3. Highway Vehicle Surveillance Dataset (HVSD)



\*\*Source:\*\* Mendeley Data  

\*\*DOI:\*\* 10.17632/zdgmdg7p25.1  

\*\*Purpose:\*\* Testing and demonstrating vehicle detection under different road and weather conditions.



\### Video Details



| Video | Frames | FPS | Resolution | Duration |

|---|---:|---:|---|---:|

| day.mp4 | 149 | 30.17 | 3840×2160 | 4.94 sec |

| night.mp4 | 352 | 25.07 | 1280×590 | 14.04 sec |

| rain.mp4 | 194 | 30.13 | 704×432 | 6.44 sec |



\### Extracted Frames



Frames were extracted at intervals of five frames.



| Video | Extracted Frames |

|---|---:|

| Day | 30 |

| Night | 71 |

| Rain | 39 |

| \*\*Total\*\* | \*\*140\*\* |



\### Frame Validation



\- Total extracted frames: 140

\- Readable frames: 140

\- Invalid frames: 0

\- Frames are stored in separate day, night, and rain folders.

\- Image resizing was performed where required.



\*\*Observation:\*\* The extracted frames are unlabeled. They will be used for demonstration and testing after the detection pipeline is prepared. They should not be added to supervised training without annotations.



\## 4. Dataset Suitability



| Requirement | Dataset | Status |

|---|---|---|

| Vehicle detection training | Mendeley Vehicle Detection | Suitable for initial training |

| Model validation | Mendeley Vehicle Detection | Available |

| Model testing | Mendeley Vehicle Detection | Available |

| Day-condition demonstration | HVSD | Available |

| Night-condition demonstration | HVSD | Available |

| Rain-condition demonstration | HVSD | Available |

| Traffic density analysis | Both datasets | To be implemented |

| Traffic signal optimization | Project logic/simulation | To be implemented |



\## 5. Current Limitations



1\. Numeric class meanings in the Mendeley annotations are not yet verified.

2\. The Mendeley dataset has an imbalanced class distribution.

3\. HVSD contains only a small amount of video footage.

4\. The 140 extracted HVSD frames do not have annotations.

5\. Tracking, congestion analysis, and traffic signal optimization have not yet been implemented.



\## 6. Conclusion



The collected datasets provide an initial foundation for developing the AI-Powered Traffic Flow Optimization System.



The Mendeley Vehicle Detection dataset will be used for initial supervised vehicle detector training and evaluation. The HVSD videos will be used to demonstrate and test the detection pipeline under day, night, and rainy conditions.



Further work will include class mapping verification, YOLO configuration, model training, vehicle tracking, traffic density estimation, congestion analysis, dynamic signal timing, and simulation.



\## 7. Current Project Status



\*\*Dataset collection:\*\* Completed  

\*\*Dataset structure inspection:\*\* Completed  

\*\*Annotation validation:\*\* Completed  

\*\*Video frame extraction:\*\* Completed  

\*\*Dataset verification report:\*\* Completed  

\*\*YOLO configuration:\*\* Pending  

\*\*Model training:\*\* Pending

