# Video and Image Processing Studio

This Flask-based web application provides a suite of tools for creating and manipulating multimedia content, including captioned videos, merged clips, and image overlays.

## Table of Contents
- [Features](#features)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Setup and Installation](#setup-and-installation)
- [How to Run](#how-to-run)
- [How to Use](#how-to-use)
- [Application Endpoints](#application-endpoints)

## Features

- **Image Captioning**: Add text to images with customizable fonts, sizes, colors, and background boxes.
- **Text-to-Speech (TTS) Video Generation**: Automatically generate an audio narration from the caption text using a local TTS engine (Kokoro) and combine it with the captioned image to create an MP4 video.
- **Video Merging**: Select and combine up to four separate MP4 files into a single video, with an optional title frame.
- **Avatar Video Creation**: Generate an animated avatar video by running a dedicated external Python script.
- **Audio Format Conversion**: Convert various audio formats (e.g., M4A, WAV) to MP3 using FFmpeg.
- **Image Overlay Studio**: A drag-and-drop interface to upload base images and overlays, position the overlays, and save the final composite image.
- **Image Series Video**: Create a video slideshow from a series of images combined with a single audio file.
- **Media Management**: Upload and manage images and audio files directly through the web interface.

## Project Structure

The project is organized into the following main directories:

```
/
├── studio.py               # Main Flask application file
├── requirements.txt        # Python package dependencies
├── templates/              # HTML templates for the web interface
└── static/                 # All static assets, served directly
    ├── fonts/              # TTF font files for captioning
    ├── results/            # Output directory for generated images, videos, and audio
    ├── user_uploads/       # Directory for user-uploaded base images
    ├── sources/            # Media files used for avatar creation
    ├── overlays/           # Uploaded overlay images
    └── ...                 # Other asset directories
```

## Requirements

### Software
- **Python 3.9+**
- **FFmpeg**: The application relies on `ffmpeg` and `ffprobe` for all audio and video processing. These must be installed and accessible in your system's PATH.
- **Kokoro TTS Server**: A local Text-to-Speech engine is expected to be running at `http://localhost:8880`.

### Python Packages
The required Python libraries are listed in `requirements.txt`.

### Models
- **Balacoon TTS Model**: The application is configured to use a specific Balacoon TTS model file located at `/home/jack/hidden/en_us_cmuartic_jets_cpu.addon`. You must update this path in `studio.py` if your model is located elsewhere.

## Setup and Installation

1.  **Clone the Repository (Example)**
    ```bash
    git clone <your-repository-url>
    cd <repository-directory>
    ```

2.  **Set Up a Python Environment**
    It is highly recommended to use a virtual environment.
    ```bash
    python -m venv venv
    source venv/bin/activate
    ```

3.  **Install Python Dependencies**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Install FFmpeg**
    - **On Debian/Ubuntu**:
      ```bash
      sudo apt update && sudo apt install ffmpeg
      ```
    - **On macOS (using Homebrew)**:
      ```bash
      brew install ffmpeg
      ```

5.  **Set Up Local Services**
    - Ensure your **Kokoro TTS server** is running and accessible at `http://localhost:8880`.
    - Make sure the **Balacoon TTS model** file is present at the path specified in `studio.py` or update the path accordingly.

## How to Run

Once the setup is complete, you can start the Flask application:

```bash
python studio.py
```

The application will be available at `http://0.0.0.0:5300` in your web browser.

## How to Use

### Creating a Captioned Video
1.  Navigate to the main page.
2.  Upload a base image or use the default.
3.  Enter your desired text in the "Caption Text" box.
4.  Customize the font, size, text color, and background box color.
5.  Click **"Generate Image"**. The captioned image will appear.
6.  Select a speaker voice from the dropdown menu.
7.  Click **"Create MP4"**. The application will generate the audio and combine it with the image to produce a video.

### Merging Videos
1.  Navigate to the `/join_four` endpoint.
2.  A list of available videos in the `static/results` directory will be displayed.
3.  Assign a unique position (1-4) to four different videos you wish to merge.
4.  Click the **"Merge Videos"** button. The final merged video, with a title frame, will be displayed.

### Using the Overlay Studio
1.  Navigate to the `/addlogo` endpoint.
2.  Upload a base image and one or more overlay images using the respective forms.
3.  Select your desired base image from the gallery.
4.  Click on the overlay images to add them to the canvas.
5.  Drag and drop the overlays to position them as needed.
6.  Click **"Save Result"** to generate and save the final composite image.

## Application Endpoints

- `/`: Main page for creating captioned images and videos.
- `/join_four`: Page for merging four videos.
- `/merge`: Handles the video merging logic.
- `/upload_media`: Upload images and select audio for avatar creation.
- `/make_avatar`: Triggers the avatar generation script.
- `/convert`: Page for converting audio files to MP3.
- `/addlogo`: The Image Overlay Studio.
- `/generate_video`: Create a video from a sequence of 10 random images and an audio file.
- `/size_paste`: An image utility to resize and paste images onto a standard canvas.
