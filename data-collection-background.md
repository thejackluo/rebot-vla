# Background Study: How Robot Manipulation Data Gets Collected

**Project:** IL/RL for Manipulation with the reBot Arm (Georgia Tech VIP, IVALab)
**Author:** Achyut Venkatesh
**Last updated:** December 2026

This document covers the *Background Study (data collection mechanisms)* item on our project sheet:

> Find 8 or more companies and their data collection methods. Analyze the different strategies and data collection needs. What are the challenges? What published methods are out there? What code is available, and how do we use it to build solutions compatible with our robots?

It ends with concrete recommendations for our reBot setup (Section 6) and a list of open-source code we can reuse (Section 7).

> **Note on numbers:** Hours, demo counts and funding figures below are what each company or paper reported, as of December 2026. Most company figures are self-reported and not independently verified.

---

## Contents

1. [The five ways to collect manipulation data](#1-the-five-ways-to-collect-manipulation-data)
2. [Companies (9)](#2-companies)
3. [Published methods and datasets](#3-published-methods-and-datasets)
4. [Side-by-side comparison](#4-side-by-side-comparison)
5. [Challenges](#5-challenges)
6. [What this means for our reBot setup](#6-what-this-means-for-our-rebot-setup)
7. [Code we can reuse](#7-code-we-can-reuse)
8. [References](#8-references)

---

## 1. The five ways to collect manipulation data

Almost every company and paper below fits into one of these buckets:

| # | Method | What gets recorded | Robot needed during collection? |
|---|---|---|---|
| A | **Leader-follower teleoperation** | A human moves a small "leader" arm; the real "follower" robot copies it joint-by-joint. Robot joint states, actions and camera images are logged. | Yes |
| B | **VR / hand-tracking teleoperation** | A headset or camera tracks the human's hands; inverse kinematics maps them onto the robot in real time. | Yes |
| C | **Robot-free wearables** (handheld grippers, gloves) | The human does the task with a device shaped like the robot's gripper or hand, which records camera video and pose. Converted to robot actions afterward. | No |
| D | **Egocentric human video** | First-person video (head-mounted camera or glasses), sometimes with hand tracking. No robot actions at all, so actions must be inferred. | No |
| E | **Simulation / synthetic generation** | Scripted or generated demos in a physics simulator, often multiplied from a few human demos. | No (sim only) |

**Language labels** run across all five: a demo becomes much more useful for VLAs when it is paired with text such as "pick up the red cube". That text can come from an instruction typed before recording, annotators afterward, or the demonstrator speaking while they work (see the narrated demonstrations in Section 3).

A useful way to think about the trade-off is the "data pyramid" that XDOF describes: on-robot teleop data for the exact robot is the most valuable and the most expensive, generic teleop data sits in the middle, and egocentric human data is the cheapest and most plentiful layer at the bottom.

---

## 2. Companies

| Company | Method (Sec. 1) | How they collect | Scale reported | Notes |
|---|---|---|---|---|
| **Kintic** (Atlanta, GT CREATE-X) | D | A network of collectors records first-person video of everyday activity in real homes and workplaces. Captures egocentric video, exocentric (third-person) video and audio. | Not disclosed | Founded by two Georgia Tech students, Kavya Mohankumar and Pranavi Gogineni, through the CREATE-X Startup Launch program (summer 2026). The one our sheet mentions. |
| **Scale AI** (Physical AI Data Engine) | A, C, D + annotation | Its own robotics prototyping lab in San Francisco plus contributors worldwide. Annotates demos and test-trains policies on datasets before listing them. | 100,000+ production hours by Sept 2025; site claims 1,000+ hours uploaded per day | Lists Physical Intelligence, Generalist and Dyna as customers. Also a partner on EgoVerse with Georgia Tech and others. |
| **XDOF** (Berkeley / San Mateo) | A, B, D | Teleop on the customer's actual robot, generic teleop with GELLO-style devices, and egocentric capture from collectors wearing sensors. | Released **ABC-130K**: 130,000+ demos across 195 bimanual tasks (open-source) | Founded by the authors of GELLO (Philipp Wu, Fred Shentu). Raised $70M in June 2026. |
| **Generalist AI** | C | "Data hands": low-cost wearable pincer devices that record micro-movements and video while people do manual work. | 270,000 hours at GEN-0 launch (Nov 2025); 500,000+ hours by GEN-1 (2026) | Pretrains on human data, then adapts to a specific robot. Approach is close to UMI (Sec. 3). |
| **Sunday Robotics** | C | "Skill Capture Glove" with the same shape and sensor layout as its robot's gripper, sent to households. A pipeline converts glove data into robot trajectories. | 1,000+ gloves across hundreds of households (reports vary) | Reports roughly 90% success converting glove data into robot data. Trains its home robot with no teleop data. |
| **Build AI** | D | Head-mounted monocular fisheye cameras worn by factory workers. | Egocentric-10K (10k hrs, 2,153 workers), Egocentric-100K, Egocentric-1M (~1M hrs, Apr 2026) | Datasets are on Hugging Face under Apache 2.0. No audio and no robot actions. |
| **Dyna Robotics** | D (+ teleop fine-tuning) | Large egocentric video corpus for pretraining. | Reports growing from 1,000 to 1M+ hours of egocentric footage | Reported a task-success jump from 20% to 53% for Dyna-2 after scaling up the data. |
| **Micro1** | D | Gig workers in 50+ countries record egocentric video. | Not disclosed | $35M Series A. Example of the "crowdsourced video" business model. |
| **Kinetic Blocks** (Oslo) | Marketplace (A, D) | Two-sided marketplace where suppliers list datasets and buyers license them. | Beta opened Sept 2026 | Accepts egocentric video, teleop recordings and robot execution data. Supports the **LeRobot v3.0** format. |

**Patterns across the companies**

- **Most money is going into robot-free collection (C and D)** because it scales without buying robots. Generalist, Sunday, Build AI, Dyna and Kintic all rely mainly on human data.
- **Teleop still matters for the final step.** XDOF ranks on-robot teleop as most valuable, and several companies use human data for pretraining but teleop data for fine-tuning on a specific robot.
- **The closer the collection device matches the robot, the easier the transfer.** Sunday's glove copies its gripper's geometry; Generalist's data hands and UMI use a parallel-jaw gripper.
- **Format standardization is starting.** LeRobot v3.0 shows up in marketplaces and newer collection tools.

---

## 3. Published methods and datasets

### Leader-follower teleoperation (Method A)

| Method | Key idea | Cost | Why it matters for us |
|---|---|---|---|
| **ALOHA / ALOHA 2** (Stanford, Google DeepMind) | Human backdrives leader arms; follower arms copy them through joint-space mapping. Dynamixel-based. | Under $20k for the original bimanual system | The reference leader-follower design. ALOHA 2 ships a MuJoCo model with system identification. |
| **GELLO** (UC Berkeley) | A scaled-down, kinematically equivalent replica of the target arm, made from 3D-printed parts with servos as joint encoders. Built for Franka, UR5 and xArm. | Under $300 in parts | Very close to what our team is building. Their user study found it more reliable and efficient than VR controllers or a 3D SpaceMouse. |
| **U-Arm** (SJTU) | Ultra-cheap 3D-printed leader arms that work with most commercial arms. | ~$51 BOM for a 6-DoF leader | Shows a leader arm doesn't need expensive Dynamixels. |
| **DROID** (13 institutions) | Franka arm, two external stereo cameras and a wrist camera, teleoperated with an Oculus Quest 2. Everything on a portable desk. | — | 76k trajectories (350 hours) across 564 scenes. Shows how much scene diversity helps. |

### VR and hand-tracking teleoperation (Method B)

| Method | Key idea | Why it matters for us |
|---|---|---|
| **Open-TeleVision** (UCSD, MIT) | Operator wears a VR headset (Apple Vision Pro in the paper) and sees the robot's stereo view; hand pose is mapped to the robot with IK and retargeting. | The IK-from-hand-pose approach is the same one we'd use for webcam hand tracking. |
| **ARMADA** (Apple) | AR overlay of a virtual robot on the user's hands in Vision Pro, so people can collect bare-hand data while seeing what the robot would do. | Robot-free collection with live feedback, useful for keeping human demos within the reBot's joint limits. |

### Robot-free wearables (Method C)

| Method | Key idea | Why it matters for us |
|---|---|---|
| **UMI** (Stanford, Columbia, TRI) | Handheld 3D-printed parallel-jaw gripper with a GoPro as the only sensor. The same camera and fingers are mounted on the robot so observations match. | Cheap and portable. The idea of matching camera placement between human and robot is directly reusable. |
| **DexCap** (Stanford) | Mocap gloves plus a chest-mounted RGB-D and SLAM camera rig powered from a backpack. | Reports ~3x faster collection than teleop. Relevant to our "translate to glove method" item. |
| **OSMO** (Meta, Berkeley) | Open-source glove with 12 three-axis tactile sensors, compatible with hand-tracking methods. | Adds touch data that video can't capture. Design files are public. |

### Egocentric human video (Method D)

| Method | Key idea | Why it matters for us |
|---|---|---|
| **EgoMimic** (Georgia Tech, Danfei Xu's lab) | Project Aria glasses record first-person video, 3D hand tracking and SLAM; a policy co-trains on human and robot data. | Georgia Tech work. Found that an extra hour of human hand data was worth much more than an extra hour of robot data. Directly relevant to our ego-map team. |
| **EgoVerse** (Scale AI + GT, Stanford, ETH, MIT, UCSD, Meta and others) | Large egocentric dataset plus an open training pipeline for human + robot co-training. | Cross-lab evidence that mixing human and robot data improves robot performance. |

### Simulation and synthetic data (Method E)

| Method | Key idea | Why it matters for us |
|---|---|---|
| **MimicGen** (NVIDIA, UT Austin) | Splits a few human demos into object-relative segments, moves them to new object poses in sim, and keeps the ones that succeed. | 50,000+ demos from ~200 human demos. We could use this on the reBot MuJoCo model. |

### Language and audio labels (cross-cutting)

| Method | Key idea | Why it matters for us |
|---|---|---|
| **Narrated demonstrations** (Sermanet et al., 2018) | Head-mounted GoPro plus a microphone; the demonstrator narrates, speech is transcribed automatically, and timestamps line words up with video. | Basically our "Audio Assist" item, done years ago with an older speech API. Whisper would do this better today. |
| **Interactive Language / Language-Table** (Google) | Collect lots of robot play data, then relabel segments with language after the fact. | 440k real demos with language. Shows relabeling after collection works at scale. |

### Large pooled datasets

| Dataset | Size | Format |
|---|---|---|
| **Open X-Embodiment** | 1M+ trajectories, 22 robot types, 21 institutions | RLDS (TFRecord) |
| **DROID** | 76k trajectories, 350 hours | RLDS |
| **ABC-130K** (XDOF) | 130k+ bimanual demos | — |
| **Egocentric-10K / 100K / 1M** (Build AI) | 10k / 100k / ~1M hours of factory video | WebDataset |

---

## 4. Side-by-side comparison

Ratings are our own judgment from the sources above (High / Med / Low).

| | A. Leader-follower | B. VR teleop | C. Wearables | D. Egocentric video | E. Simulation |
|---|---|---|---|---|---|
| **Gives exact robot actions** | High | High | Med (converted) | Low (inferred) | High (in sim) |
| **Cost per hour of data** | High | High | Med | Low | Very low |
| **Can scale to many places** | Low | Low | High | Very high | Very high |
| **Embodiment gap to our robot** | None | Low | Med | High | Sim-to-real gap |
| **Hardware we already have** | Building it now | Need headset | Need to build | Webcam / phone | reBot MuJoCo model |
| **Language labels** | Easy to add | Easy to add | Easy to add | Often missing | Free (scripted) |

---

## 5. Challenges

1. **Embodiment gap.** A human hand is not a reBot gripper. Human data needs retargeting, and policies trained only on human data usually still need some robot data.
2. **Recovering actions from video.** Egocentric video has no joint commands. Hand tracking gives an estimate, which is noisy when the hand is hidden behind an object.
3. **Calibration and sync.** Cameras, joint encoders and audio run on different clocks. Bad timestamps quietly ruin a dataset.
4. **Quality control.** Failed or jerky demos hurt training. Every serious pipeline above (Scale, XDOF) runs QA before data is used.
5. **Diversity vs. consistency.** DROID and Build AI show more scenes help generalization, but every new scene adds setup and calibration work.
6. **Language labels are expensive** unless they are captured during recording (narration) or generated afterward.
7. **Operator effort and fatigue.** Teleop is tiring; ALOHA 2 and GELLO both put a lot of work into making the leader easy to use.
8. **Privacy and consent** for egocentric video in homes and workplaces. Kintic and Build AI both stress consent-verified collection.

---

## 6. What this means for our reBot setup

Mapped to the items on our project sheet:

| Sheet item | Recommendation | Based on |
|---|---|---|
| **Leader/Follower method** | Keep the GELLO-style design: a scaled, kinematically matched leader with servos as encoders. Use ALOHA 2's gravity-compensation idea to cut operator fatigue. | GELLO, ALOHA 2, U-Arm |
| **Human duplication method** | Start with webcam hand tracking mapped to the reBot via IK in MuJoCo. Later, co-train on human + robot data the way EgoMimic does, sharing work with the ego-map team. | EgoMimic, EgoVerse, Open-TeleVision |
| **Translate to glove method** | Look at OSMO (open-source, tactile) and DexCap before designing our own. Make the glove's "gripper" match the reBot gripper, as Sunday and UMI do. | OSMO, DexCap, UMI, Sunday |
| **Audio Assist** | Record a mic during demos, transcribe with Whisper, and attach word timestamps to episode frames as subtask labels. | Narrated demonstrations, Language-Table |
| **Data and code organization** | Store every recording in **LeRobot v3.0** format (Parquet for states/actions, MP4 for cameras) with a YAML spec for joint names, units, cameras and frame rate. | LeRobot, Kinetic Blocks |
| **Scaling past what we can teleop** | Use MimicGen-style augmentation on the reBot MuJoCo model to multiply a small set of real demos. | MimicGen |

**Suggested data pyramid for our lab** (same idea as XDOF's):

1. **Top:** leader-follower demos on the real reBot. Fewest, most valuable.
2. **Middle:** simulated and MimicGen-augmented demos on the reBot MuJoCo model.
3. **Bottom:** webcam or egocentric human demos with hand tracking. Cheapest and most diverse.

---

## 7. Code we can reuse

| What | Link | Use for us |
|---|---|---|
| LeRobot (recording, dataset format, training ACT/diffusion) | https://huggingface.co/docs/lerobot | Data format + recorder + baseline policies |
| GELLO (hardware + software) | https://wuphilipp.github.io/gello_site | Leader-arm design reference |
| ALOHA 2 (hardware + MuJoCo model) | https://aloha-2.github.io | Leader-follower + sim reference |
| UMI | https://umi-gripper.github.io | Handheld gripper data collection |
| DexCap | https://github.com/j96w/DexCap | Glove + mocap pipeline |
| EgoMimic | https://egomimic.github.io | Human + robot co-training |
| Open-TeleVision | https://robot-tv.github.io | VR / hand-pose teleop |
| MimicGen | https://mimicgen.github.io | Synthetic demo generation |
| DROID | https://droid-dataset.github.io | Large dataset + hardware guide |
| Open X-Embodiment | https://robotics-transformer-x.github.io | Pretraining data |
| reBot-DevArm (official) | https://github.com/Seeed-Projects/reBot-DevArm | Robot hardware + software |
| reBot MuJoCo / web sim | https://github.com/Yang-Ci/Borot-Arm_Mujoco | Simulation of our arm |
| Build AI Egocentric-10K | https://huggingface.co/datasets/builddotai/Egocentric-10K | Example egocentric data |

---

## 8. References

**Companies**
- Kintic: https://kintic.dev/ · https://biltmoreinnovationcenter.com/the-signal/kintic-two-19-year-olds-building-the-data-layer-for-humanoid-robots
- Scale AI: https://scale.com/blog/physical-ai · https://scale.com/robotics · https://scale.com/blog/egoverse
- XDOF: https://techcrunch.com/2026/06/17/collecting-robot-training-data-is-dirty-unglamorous-work-some-ai-labs-are-already-paying-xdof-to-do-it/ · https://theaiinsider.tech/2026/06/18/robotics-infrastructure-startup-xdof-emerges-from-stealth-with-70m/
- Generalist AI: https://generalistai.com/blog/gen-0 · https://boldstart.vc/news/generalistai-when-robots-start-to-improvise-welcome-to-boldstart/
- Sunday Robotics: https://sacra.com/chat/h/537fc3db-fe59-4ad1-b5e8-012369e1dbb1/ · https://arxiv.org/pdf/2611.06724
- Build AI: https://huggingface.co/datasets/builddotai/Egocentric-10K · https://www.labellerr.com/blog/egocentric-datasets-robotics/
- Dyna Robotics: https://cryptobriefing.com/robotics-labs-motion-video-data-ai/
- Micro1: https://www.teahose.com/guides/robotics-training-data
- Kinetic Blocks: https://www.humanoidsdaily.com/news/kinetic-blocks-opens-marketplace-for-humanoid-training-data

**Papers**
- Zhao et al., *Learning Fine-Grained Bimanual Manipulation with Low-Cost Hardware* (ALOHA), 2023. https://arxiv.org/abs/2304.13705
- ALOHA 2 Team, *ALOHA 2*, 2024. https://arxiv.org/abs/2405.02292
- Wu et al., *GELLO*, 2023. https://arxiv.org/abs/2309.13037
- Zou et al., *U-Arm*, 2025. https://arxiv.org/abs/2509.02437
- Khazatsky et al., *DROID*, 2024. https://arxiv.org/abs/2403.12945
- Cheng et al., *Open-TeleVision*, 2024. https://arxiv.org/abs/2407.01512
- Nechyporenko et al., *ARMADA*, 2024. https://arxiv.org/abs/2412.10631
- Chi et al., *Universal Manipulation Interface (UMI)*, 2024. https://arxiv.org/abs/2402.10329
- Wang et al., *DexCap*, 2024. https://arxiv.org/abs/2403.07788
- Yin et al., *OSMO tactile glove*, 2025. https://arxiv.org/abs/2512.08920
- Kareer et al., *EgoMimic*, 2024. https://arxiv.org/abs/2410.24221
- Mandlekar et al., *MimicGen*, 2023. https://arxiv.org/abs/2310.17596
- Sermanet et al., *Reward Learning from Narrated Demonstrations*, 2018. https://arxiv.org/abs/1804.10692
- Lynch et al., *Interactive Language*, 2022. https://arxiv.org/abs/2210.06407
- Open X-Embodiment Collaboration, *Open X-Embodiment*, 2023. https://arxiv.org/abs/2310.08864
