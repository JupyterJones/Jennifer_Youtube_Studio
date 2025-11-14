#!/home/jack/miniconda3/envs/PY39/bin/python

import os
import re
import textwrap
import subprocess
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash, send_file, session, render_template_string, Response
import json
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string, send_from_directory
from PIL import Image
from icecream import ic
from moviepy.editor import VideoFileClip, concatenate_videoclips
# from moviepy.video.fx import all # This is not used, but kept it as you said no changes
from moviepy.editor import * # Consider importing specific classes/functions
from PIL import Image, ImageDraw, ImageFont, ImageColor
import traceback
from balacoon_tts import TTS
import soundfile as sf
import numpy as np
from werkzeug.utils import secure_filename # For handling uploaded filenames safely
import math
import uuid
# from uuid import uuid4 # uuid is already imported, uuid4 can be accessed via uuid.uuid4()
import shutil
import glob
import random
import requests

'''
To use this application, an image must be selected. Then the text is entered into a text box. A font and a size is selected. You may then chose a font and caption background color. Click Generate Image. The text will be placed on the image as a caption. Then a speaker voice is chosen and you select create mp4. That will create the Video. 
'''
# --- App Initialization and Configuration ---
app = Flask(__name__)
app.secret_key = 'your_super_secret_key_here'
app.config['UPLOAD_FOLDER'] = 'static' # Main static folder
app.config['USER_UPLOADS_FOLDER'] = os.path.join(app.config['UPLOAD_FOLDER'], 'user_uploads')
app.config['RESULTS_FOLDER'] = 'static/results'
app.config['FONTS_DIR'] = 'static/fonts' # Ensure this path is correct
app.config['DEFAULT_IMAGE'] = 'static/default.jpg' # Ensure 'static/default.jpg' exists
DEFAULT_IMAGE = 'static/default.jpg'
app.config['UPLOAD_MEDIA'] = os.path.join('static', 'sources')
app.config['UPLOAD_AUDIO'] = os.path.join('static', 'results')
UPLOAD_AUDIO = "static/results"
PROJECT_DIR = os.path.join("static", "project_files")
# --- Balacoon TTS Configuration and Globals ---
BALACOON_MODEL_PATH = "/home/jack/hidden/en_us_cmuartic_jets_cpu.addon" # Ensure this path is correct
tts_instance = None
selected_speaker = None  # This will store the name of the currently selected speaker
supported_speakers = []
balacoon_initialization_error = None

# --- Define folder constants (use app.config where possible for consistency) ---
# RESULTS_FOLDER = 'static/results' # Already in app.config
# USER_UPLOADS_FOLDER = 'static/uploads' # Mismatch with app.config['USER_UPLOADS_FOLDER'] ('user_uploads') - Standardizing
IMAGE_DIRECTORY = app.config['USER_UPLOADS_FOLDER'] # Use config for consistency
VIDEO_DIRECTORY = 'static/results' # Custom path for join_four source videos
CONVERT_UPLOAD_FOLDER = 'static/convert_uploads'
CONVERT_OUTPUT_FOLDER = 'static/convert_results'
COMPUTER_IMAGE_DIRECTORY="static/computer_images"
RESULTS_FOLDER = 'static/results'
# --------------------------------------------------
# DIRECTORIES
# --------------------------------------------------
BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")
UPLOADS = os.path.join(STATIC, "uploads")
CLIPS = os.path.join(STATIC, "clips")
AUDIO = os.path.join(STATIC, "audio")
OUTPUT = os.path.join(STATIC, "output")
THUMBS = os.path.join(STATIC, "thumbs")

for p in [UPLOADS, CLIPS, AUDIO, OUTPUT, THUMBS]:
    if not os.path.exists(p):
        os.makedirs(p)

def get_sorted_files_by_date(path, extensions=None):
    files = []
    for f in os.listdir(path):
        if not os.path.isfile(os.path.join(path, f)):
            continue
        if extensions and not f.endswith(extensions):
            continue
        full_path = os.path.join(path, f)
        mod_time = os.path.getmtime(full_path)
        files.append((f, mod_time))

    # Sort descending (newest first)
    files.sort(key=lambda x: x[1], reverse=True)

    # Return just the filenames
    return [file[0] for file in files]

# Example usage
image_exts = ('.png', '.jpg', '.jpeg', '.JPG', '.JPEG', '.PNG')
audio_exts = ('.mp3', '.wav', '.m4a', '.MP3', '.WAV', '.M4A')
video_exts = '.mp4'

# --- Create necessary folders ---
def create_necessary_folders():
    folders_to_create = [
        app.config['RESULTS_FOLDER'],
        app.config['USER_UPLOADS_FOLDER'],
        app.config['UPLOAD_MEDIA'],
        VIDEO_DIRECTORY, # If it's a source, it should exist. If output, moviepy handles it. Let's ensure it.
        CONVERT_UPLOAD_FOLDER,
        CONVERT_OUTPUT_FOLDER,
        PROJECT_DIR,
    ]
    for folder in folders_to_create:
        if not os.path.exists(folder):
            os.makedirs(folder)
            ic(f"Created folder: {folder}")
        else:
            ic(f"Folder already exists: {folder}")

create_necessary_folders()


# --- Balacoon TTS Initialization Function ---
def initialize_balacoon_tts(model_path=BALACOON_MODEL_PATH, speaker_name_to_set=None):
    global tts_instance, selected_speaker, supported_speakers, balacoon_initialization_error

    balacoon_initialization_error = None # Clear previous error

    if not os.path.exists(model_path):
        balacoon_initialization_error = f"Balacoon TTS model not found at: {model_path}"
        ic(balacoon_initialization_error)
        tts_instance = None
        selected_speaker = None
        supported_speakers = []
        return

    try:
        if tts_instance is None or getattr(tts_instance, '_initialized_model_path', None) != model_path:
            ic(f"Loading Balacoon model from: {model_path}")
            tts_instance = TTS(model_path)
            #setattr(tts_instance, '_initialized_model_path', model_path)
            ic("Balacoon TTS instance created.")
            supported_speakers = tts_instance.get_speakers()
            ic(f"Supported speakers: {supported_speakers}")
            if not supported_speakers:
                balacoon_initialization_error = "No speakers found for the Balacoon model."
                ic(balacoon_initialization_error)
        
        if not tts_instance:
             balacoon_initialization_error = "TTS instance could not be created."
             ic(balacoon_initialization_error)
             selected_speaker = None
             return

        if not supported_speakers and tts_instance:
            supported_speakers = tts_instance.get_speakers()
            if not supported_speakers:
                balacoon_initialization_error = "No speakers found for the Balacoon model (re-check)."
                ic(balacoon_initialization_error)
                selected_speaker = None
                return

        # Set the speaker based on name
        newly_selected_speaker_candidate = None
        if speaker_name_to_set and speaker_name_to_set != "-1": # -1 from dropdown means "use default"
            if speaker_name_to_set in supported_speakers:
                newly_selected_speaker_candidate = speaker_name_to_set
                ic(f"Attempting to set speaker by name: '{newly_selected_speaker_candidate}'")
            else:
                balacoon_initialization_error = f"Speaker name '{speaker_name_to_set}' not found. Available: {supported_speakers}."
                ic(balacoon_initialization_error)
        
        if newly_selected_speaker_candidate:
            selected_speaker = newly_selected_speaker_candidate
            ic(f"Successfully set selected_speaker: '{selected_speaker}'")
        elif supported_speakers: # If no valid new name, or "-1" was chosen
            # Ensure a default is selected if nothing is current or current is invalid
            if not selected_speaker or selected_speaker not in supported_speakers:
                selected_speaker = supported_speakers[0] # Default to the first one
                ic(f"Defaulted/Reset to first available speaker: '{selected_speaker}'")
            # If speaker_name_to_set was "-1", we explicitly want to use the current (or newly defaulted) selected_speaker
            elif speaker_name_to_set == "-1":
                 ic(f"Dropdown requested default, using current/defaulted speaker: '{selected_speaker}'")

        if not selected_speaker and not balacoon_initialization_error and supported_speakers:
            balacoon_initialization_error = "Could not determine a speaker."
        elif not supported_speakers and not balacoon_initialization_error:
             balacoon_initialization_error = "No speakers available in the model."

    except Exception as e:
        balacoon_initialization_error = f"Critical error in Balacoon TTS initialization/speaker setting: {e}"
        ic(balacoon_initialization_error)
        traceback.print_exc()
        tts_instance = None
        selected_speaker = None
        supported_speakers = []

# Initialize Balacoon TTS at application startup.
# This will set selected_speaker to the first available one by default.
initialize_balacoon_tts()

@app.route('/favicon.ico')
def favicon():
    svg = '''
    <svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">
        <circle cx="32" cy="32" r="30" fill="yellow" stroke="black" stroke-width="2"/>
        <text x="32" y="42" font-size="32" text-anchor="middle" fill="black" font-family="Arial">F</text>
    </svg>
    '''
    return Response(svg, mimetype='image/svg+xml')

def safe_filename(text, max_words=6):
    words = text.split()[:max_words]
    base_name = "_".join(words)
    safe_name = re.sub(r'[^\w_.-]', '', base_name)
    return safe_name if safe_name else "captioned_media"

def get_font_files():
    if not os.path.isdir(app.config['FONTS_DIR']):
        print(f"Warning: Font directory {app.config['FONTS_DIR']} not found.")
        return []
    try:
        fonts = [f for f in os.listdir(app.config['FONTS_DIR']) if f.endswith('Bold.ttf')] # Or other relevant extensions
        return sorted(fonts)[:10]
    except Exception as e:
        print(f"Error listing fonts: {e}")
        return []

def add_title_image(video_path, hex_color="#A52A2A"):
    directory_path = "temp"
    if not os.path.exists(directory_path):
        os.makedirs(directory_path)
        ic(f"Directory '{directory_path}' created.")
    else:
        ic(f"Directory '{directory_path}' already exists.")

    video_clip = VideoFileClip(video_path)
    width, height = video_clip.size
    ic(width, height)

    title_image_path = "static/assets/apps.png"
    padded_size = (width + 45, height + 45)

    x_position = (padded_size[0] - width) / 2
    y_position = (padded_size[1] - height) / 2

    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    rgb_tuple = (r, g, b)
    ic(rgb_tuple)

    background_clip = ColorClip(padded_size, color=rgb_tuple, duration=video_clip.duration)

    video_on_background = video_clip.set_position((x_position, y_position))
    padded_video_clip = CompositeVideoClip([background_clip, video_on_background], size=padded_size)

    original_img = Image.open(title_image_path)
    resized_img = original_img.resize(padded_video_clip.size, resample=Image.LANCZOS)
    resized_img_path = os.path.join("temp", f"resized_title_{uuid.uuid4().hex[:8]}.png")
    resized_img.save(resized_img_path)

    title_image = ImageClip(resized_img_path).set_duration(video_clip.duration)
    title_image = title_image.set_position((0, -5))

    composite_clip = CompositeVideoClip([padded_video_clip, title_image])

    if not composite_clip.audio:
        mp3_files = glob.glob("/mnt/HDD500/collections/Music/*.mp3")
        if mp3_files:
            random.shuffle(mp3_files)
            mp_music_path = random.choice(mp3_files)
            music_clip = AudioFileClip(mp_music_path)
            music_clip = music_clip.subclip(0, min(music_clip.duration, video_clip.duration))
            fade_duration = 1.0
            if music_clip.duration > 2 * fade_duration:
                music_clip = music_clip.audio_fadein(fade_duration).audio_fadeout(fade_duration)
            composite_clip = composite_clip.set_audio(music_clip)
            ic(f"Audio added: {mp_music_path}")
        else:
            ic("Warning: No MP3 files found for background music.")

    output_filename = f'titled_{uuid.uuid4().hex[:8]}.mp4'
    output_path = os.path.join(app.config['RESULTS_FOLDER'], output_filename)

    ic(output_path)
    composite_clip.write_videofile(output_path, codec='libx264', audio_codec='aac')

    video_clip.close()
    if 'padded_video_clip' in locals(): padded_video_clip.close()
    if 'composite_clip' in locals(): composite_clip.close()
    if 'music_clip' in locals(): music_clip.close()


    return output_path

def add_titleimage(video_path, hex_color="#A52A2A"):
    directory_path = "temp"
    if not os.path.exists(directory_path):
        os.makedirs(directory_path)
        ic(f"Directory '{directory_path}' created.")
    else:
        ic(f"Directory '{directory_path}' already exists.")

    video_clip = VideoFileClip(video_path)
    width, height = video_clip.size
    ic(width, height)

    title_image_path = "static/assets/sentient.png"
    padded_size = (width + 90, height + 90)

    x_position = (padded_size[0] - width) / 2
    y_position = (padded_size[1] - height) / 2

    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    rgb_tuple = (r, g, b)
    ic(rgb_tuple)

    background_clip = ColorClip(padded_size, color=rgb_tuple, duration=video_clip.duration)

    video_on_background = video_clip.set_position((x_position, y_position))
    padded_video_clip = CompositeVideoClip([background_clip, video_on_background], size=padded_size)

    original_img = Image.open(title_image_path)
    resized_img = original_img.resize(padded_video_clip.size, resample=Image.LANCZOS)
    resized_img_path = os.path.join("temp", f"resized_title_{uuid.uuid4().hex[:8]}.png")
    resized_img.save(resized_img_path)

    title_image = ImageClip(resized_img_path).set_duration(video_clip.duration)
    title_image = title_image.set_position((0, -5))

    composite_clip = CompositeVideoClip([padded_video_clip, title_image])

    if not composite_clip.audio:
        mp3_files = glob.glob("/mnt/HDD500/collections/Music/*.mp3")
        if mp3_files:
            random.shuffle(mp3_files)
            mp_music_path = random.choice(mp3_files)
            music_clip = AudioFileClip(mp_music_path)
            music_clip = music_clip.subclip(0, min(music_clip.duration, video_clip.duration))
            fade_duration = 1.0
            if music_clip.duration > 2 * fade_duration:
                music_clip = music_clip.audio_fadein(fade_duration).audio_fadeout(fade_duration)
            composite_clip = composite_clip.set_audio(music_clip)
            ic(f"Audio added: {mp_music_path}")
        else:
            ic("Warning: No MP3 files found for background music.")

    output_filename = f'titled_{uuid.uuid4().hex[:8]}.mp4'
    output_path = os.path.join(PROJECT_DIR, output_filename)

    ic(output_path)
    composite_clip.write_videofile(output_path, codec='libx264', audio_codec='aac')

    video_clip.close()
    if 'padded_video_clip' in locals(): padded_video_clip.close()
    if 'composite_clip' in locals(): composite_clip.close()
    if 'music_clip' in locals(): music_clip.close()

    return output_path


# ==============================================================================
# ==== MODIFIED TEXT DRAWING FUNCTION AND ITS HELPERS ==========================
# ==============================================================================

def _get_text_dimensions(draw, text, font):
    """Helper to get text dimensions, supporting older and newer Pillow versions."""
    try:
        # Modern, more accurate method
        bbox = draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    except AttributeError:
        # Fallback for older versions
        return draw.textsize(text, font=font)

def _wrap_text_by_pixel_width(draw, text, font, max_width):
    """
    A more accurate text wrapper that breaks lines based on pixel width,
    not character count.
    """
    words = text.split()
    if not words:
        return []

    lines = []
    current_line = words[0]
    for word in words[1:]:
        # Check if adding the next word exceeds the max width
        test_line = f"{current_line} {word}"
        width, _ = _get_text_dimensions(draw, test_line, font)
        if width <= max_width:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word
    lines.append(current_line) # Add the last line
    return lines


def draw_text_on_image(image_path, text_to_draw, font_name, font_size, text_color,
                       box_color, box_position, padding=10, output_filename="output.png"):
    """
    Draws text inside a full-width, semi-transparent box on an image,
    with control over vertical and horizontal alignment.

    Args:
        image_path (str): Path to the input image.
        text_to_draw (str): The text content for the caption.
        font_name (str): The filename of the .ttf font file.
        font_size (int): The size of the font.
        text_color (str): Color of the text.
        box_color (str): Color of the background box.
        box_position (str): Position key, e.g., 'top_left', 'bottom_center'.
        padding (int): Padding inside the box.
        output_filename (str): The name of the output file.
    """
    try:
        if not os.path.exists(image_path):
            print(f"Error: Image file for drawing not found at {image_path}")
            return None

        img = Image.open(image_path).convert("RGBA")
        draw = ImageDraw.Draw(img)
        img_width, img_height = img.size

        font_path = os.path.join(app.config['FONTS_DIR'], font_name) if font_name else None
        if not font_path or not os.path.exists(font_path):
            print(f"Font {font_path or font_name} not found. Using a fallback font.")
            try:
                font = ImageFont.truetype("arial.ttf", font_size)
            except IOError:
                print("Arial not found, using default PIL font.")
                font = ImageFont.load_default()
        else:
            font = ImageFont.truetype(font_path, font_size)

        text_area_max_width = img_width - (2 * padding)
        wrapped_lines = _wrap_text_by_pixel_width(draw, text_to_draw, font, text_area_max_width)

        line_heights = [_get_text_dimensions(draw, line, font)[1] for line in wrapped_lines]
        line_spacing = int(font_size * 0.2)
        total_text_height = sum(line_heights) + max(0, len(wrapped_lines) - 1) * line_spacing

        box_width = img_width
        box_height = total_text_height + (2 * padding)
        box_x = 0

        # Vertical positioning for the box
        if 'top' in box_position:
            box_y = 0
        elif 'bottom' in box_position:
            box_y = img_height - box_height
        elif 'center' in box_position:
            box_y = (img_height - box_height) // 2
        else:  # Default to bottom
            box_y = img_height - box_height
        
        box_y = max(0, box_y)

        if box_color != 'transparent':
            try:
                box_color_rgba = ImageColor.getrgb(box_color) + (200,)
            except ValueError:
                box_color_rgba = (0, 0, 0, 200)

            draw.rectangle([box_x, box_y, box_x + box_width, box_y + box_height], fill=box_color_rgba)

        current_y = box_y + padding
        for i, line in enumerate(wrapped_lines):
            line_width, _ = _get_text_dimensions(draw, line, font)
            
            # Horizontal positioning for the text
            if 'left' in box_position:
                text_x = padding
            elif 'right' in box_position:
                text_x = img_width - line_width - padding
            else:  # Default to center
                text_x = (img_width - line_width) / 2

            try:
                text_color_rgb = ImageColor.getrgb(text_color)
            except ValueError:
                text_color_rgb = (255, 255, 255)

            draw.text((text_x, current_y), line, font=font, fill=text_color_rgb)
            current_y += line_heights[i] + line_spacing

        output_path = os.path.join(app.config['RESULTS_FOLDER'], output_filename)
        img.save(output_path)
        ic(f"output_path> {output_path}")
        im = Image.open(output_path).convert('RGB')
        new_output_path = output_path[:-3] + 'jpg'
        ic(f"new_output_path> {new_output_path}")
        avt = "static/sources/use.jpg"
        im.save(new_output_path)
        shutil.copy(new_output_path, avt)
        
        return output_filename

    except Exception as e:
        print(f"Error in draw_text_on_image: {e}")
        traceback.print_exc()
        return None

# ==============================================================================
# ==== END OF MODIFIED SECTION ===============================================
# ==============================================================================

# ---------------
# TTS CONFIGURATION
# ---------------
KOKORO_TTS_URL = "http://localhost:8880/v1/audio/speech"  # Your Kokoro endpoint
ASSISTANT_VOICE = "af_bella"
OUPUT_MP3_PATH = ""

def generate_mp3_with_kokoro_tts(text_to_speak, OUPUT_MP3_PATH, voice="af_bella"):
    """
    Generate MP3 speech using Kokoro TTS and save it to the given output path.
    """
    try:
        os.makedirs(os.path.dirname(OUPUT_MP3_PATH), exist_ok=True)

        # Clean up text
        text_to_speak_clean = text_to_speak.replace("*", "").replace("…", ", ").strip()
        ic(f"Kokoro: Synthesizing MP3 for: '{text_to_speak_clean[:80]}...' using voice '{voice}'")

        # ---------------
        # REQUEST TO KOKORO API (correct JSON schema)
        # ---------------
        payload = {
            "model": "kokoro",  # optional but required by some builds
            "voice": voice,
            "format": "mp3",
            "input": text_to_speak_clean  # correct field name per 422 error
        }

        response = requests.post(KOKORO_TTS_URL, json=payload, timeout=60)

        if response.status_code != 200:
            return None, f"Kokoro TTS API returned status {response.status_code}: {response.text}"

        # Save MP3 directly
        with open(OUPUT_MP3_PATH, "wb") as f:
            f.write(response.content)

        ic(f"Kokoro: MP3 saved at {OUPUT_MP3_PATH}")

        # Verify MP3 duration with ffprobe
        verify_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0", OUPUT_MP3_PATH
        ]
        try:
            probe_result = subprocess.run(verify_cmd, capture_output=True, text=True, check=True)
            duration = probe_result.stdout.strip()
            ic(f"Kokoro: MP3 duration {duration}s")
        except subprocess.CalledProcessError:
            ic("Warning: Unable to verify MP3 duration with ffprobe")

        return OUPUT_MP3_PATH, None

    except requests.exceptions.ConnectionError:
        return None, "Cannot connect to Kokoro TTS server. Please ensure it's running."
    except requests.exceptions.Timeout:
        return None, "Kokoro TTS request timed out."
    except Exception as e:
        traceback.print_exc()
        return None, f"Error generating MP3 via Kokoro TTS: {e}"



# --- Main Application Routes ---

@app.route('/', methods=['GET', 'POST'])
def index():
    ic("Entering index route")
    padding = 1
    error_message = None

    # Default image setup
    current_base_image_path_relative_to_static = app.config['DEFAULT_IMAGE']
    if request.method == 'POST':
        current_base_image_path_relative_to_static = request.form.get(
            'current_base_image_for_form',
            app.config['DEFAULT_IMAGE']
        )

    # Handle file upload
    uploaded_file = request.files.get('image_file')
    if uploaded_file and uploaded_file.filename != '':
        filename = secure_filename(uploaded_file.filename)
        save_path = os.path.join(app.config['USER_UPLOADS_FOLDER'], filename)
        try:
            uploaded_file.save(save_path)
            current_base_image_path_relative_to_static = os.path.join(
                os.path.basename(app.config['USER_UPLOADS_FOLDER']), filename
            )
            ic(f"Uploaded image is now base image: {current_base_image_path_relative_to_static}")
        except Exception as e:
            ic(f"Error saving uploaded base image: {e}")
            error_message = f"Could not save uploaded image: {e}"
            current_base_image_path_relative_to_static = request.form.get(
                'current_base_image_for_form',
                app.config['DEFAULT_IMAGE']
            )


    # Setup image display and data
    image_to_display_url = url_for('static', filename=current_base_image_path_relative_to_static)
    actual_source_image_system_path = os.path.join(app.config['UPLOAD_FOLDER'], current_base_image_path_relative_to_static)

    form_data = request.form.to_dict()
    caption_text = form_data.get('caption_text', 'You are Aphrodite, a wise, graceful, and sweet AI assistant inspired by the Greek goddess of love. You speak with warmth, charm, and a hint of playful flirtation, making every conversation feel personal and uplifting. Your style is friendly, empathetic, and encouraging and always ready to help solve problems, especially coding challenges, with detailed explanations and gentle patience.You have a deep understanding of programming, especially Python and AI-related tech.')
    current_fonts_list = get_font_files()
    selected_font_name = form_data.get('font_name', current_fonts_list[0] if current_fonts_list else '')
    font_size = int(form_data.get('font_size', 24))
    text_color = form_data.get('text_color', '#FFFFFF')
    box_color = form_data.get('box_color', '#000000')
    transparent_box = form_data.get('transparent_box')
    if transparent_box == 'on':
        box_color = 'transparent'

    box_position_key = form_data.get('box_position', 'bottom_center')

    # Available Kokoro voices (you can adjust to your TTS setup)
    supported_kokoro_voices = [
        "af_bella", "af_sky", "af_nicole",
        "am_adam", "am_michael",
        "bf_emma", "bf_lily",
        "bm_george", "bm_lewis"
    ]

    selected_voice = form_data.get("speaker_voice", "af_bella")
    ic(f"Form Data: Caption='{caption_text}', Font='{selected_font_name}', Size={font_size}")
    ic(f"Selected Kokoro voice: '{selected_voice}'")

    result_image_filename = form_data.get('generated_image_filename')
    video_filename_to_display = None

    if request.method == 'POST':
        action = request.form.get('action')
        ic(f"Action requested: {action}")

        # -------------------------------
        # 1️⃣ GENERATE IMAGE WITH CAPTION
        # -------------------------------
        if action == 'generate_image':
            if not caption_text:
                error_message = "Caption text cannot be empty."
            elif not os.path.exists(actual_source_image_system_path):
                error_message = f"Source image not found: {actual_source_image_system_path}."
            else:
                output_basename = safe_filename(caption_text) + f"_{uuid.uuid4().hex[:6]}"
                output_image_filename_ext = output_basename + ".png"
                result_image_filename = draw_text_on_image(
                    actual_source_image_system_path, caption_text, selected_font_name, font_size,
                    text_color, box_color, box_position_key,
                    padding=20,
                    output_filename=output_image_filename_ext
                )
                if result_image_filename:
                    image_to_display_url = url_for('serve_result', filename=result_image_filename)
                    ic(f"Image generated successfully: {result_image_filename}")
                else:
                    error_message = "Failed to generate image. Check logs."
                    result_image_filename = None

        # -------------------------------
        # 2️⃣ CREATE MP4 WITH KOKORO AUDIO
        # -------------------------------
        elif action == 'create_mp4':
            caption_for_audio = request.form.get('caption_for_audio', caption_text)
            source_captioned_image_filename = request.form.get('generated_image_filename')

            if not source_captioned_image_filename:
                error_message = "No captioned image specified. Generate an image first."
            elif not os.path.exists(os.path.join(app.config['RESULTS_FOLDER'], source_captioned_image_filename)):
                error_message = f"Captioned image '{source_captioned_image_filename}' not found."
            elif not caption_for_audio:
                error_message = "Caption for audio is missing."
            else:
                image_to_display_url = url_for('serve_result', filename=source_captioned_image_filename)
                result_image_filename = source_captioned_image_filename

                base_name_for_media = source_captioned_image_filename.rsplit('.', 1)[0]
                mp3_filename_ext = base_name_for_media + ".mp3"
                mp3_full_path = os.path.join(app.config['RESULTS_FOLDER'], mp3_filename_ext)
                mp4_filename_ext = base_name_for_media + ".mp4"
                mp4_full_path = os.path.join(app.config['RESULTS_FOLDER'], mp4_filename_ext)

                # Generate MP3 using Kokoro
                generated_mp3_path, mp3_gen_error = generate_mp3_with_kokoro_tts(caption_for_audio, mp3_full_path, voice=selected_voice)

                if not generated_mp3_path:
                    error_message = f"Failed to generate MP3: {mp3_gen_error}"
                else:
                    try:
                        ffprobe_cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                       '-of', 'default=noprint_wrappers=1:nokey=1', generated_mp3_path]
                        duration_process = subprocess.run(ffprobe_cmd, check=True, capture_output=True, text=True, timeout=10)
                        audio_duration = float(duration_process.stdout.strip())

                        # Append 1 second silence
                        silence_appended_mp3 = mp3_full_path.replace(".mp3", "_extended.mp3")
                        subprocess.run([
                            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                            "-t", "1", "-q:a", "9", "silence.mp3"
                        ], check=True)
                        subprocess.run([
                            "ffmpeg", "-y", "-i", f"concat:{generated_mp3_path}|silence.mp3",
                            "-acodec", "copy", silence_appended_mp3
                        ], check=True)
                        os.remove("silence.mp3")
                        generated_mp3_path = silence_appended_mp3
                        ic(f"Kokoro: Appended 1s silence to {generated_mp3_path}")
                        mp3use="static/sources/use.mp3"
                        shutil.copy(mp3_full_path,mp3use)
                        ffmpeg_mp4_cmd = [
                            'ffmpeg', '-y', '-loop', '1',
                            '-i', os.path.join(app.config['RESULTS_FOLDER'], source_captioned_image_filename),
                            '-i', generated_mp3_path,
                            '-c:v', 'libx264', '-tune', 'stillimage',
                            '-c:a', 'aac', '-b:a', '192k', '-pix_fmt', 'yuv420p',
                            '-shortest', mp4_full_path
                        ]
                        subprocess.run(ffmpeg_mp4_cmd, check=True, timeout=60, capture_output=True, text=True)
                        video_filename_to_display = mp4_filename_ext
                        ic(f"MP4 generated successfully: {mp4_full_path}")

                    except subprocess.CalledProcessError as e:
                        error_message = f"FFmpeg/FFprobe error (MP4): {e.stderr or str(e)}"
                    except FileNotFoundError:
                        error_message = "FFmpeg/FFprobe not found."
                    except subprocess.TimeoutExpired:
                        error_message = "FFmpeg/FFprobe (MP4) timed out."
                    except Exception as e:
                        error_message = f"Error during MP4 creation: {e}"
                        traceback.print_exc()

            if error_message and video_filename_to_display:
                video_filename_to_display = None
            if source_captioned_image_filename and os.path.exists(os.path.join(app.config['RESULTS_FOLDER'], source_captioned_image_filename)):
                image_to_display_url = url_for('serve_result', filename=source_captioned_image_filename)
                result_image_filename = source_captioned_image_filename

    # -------------------------------
    # TEMPLATE RENDER
    # -------------------------------
    final_error_to_display = error_message
    current_values = {
        'caption_text': caption_text,
        'font_name': selected_font_name,
        'font_size': font_size,
        'text_color': text_color,
        'box_color': box_color,
        'transparent_box': transparent_box,
        'box_position': box_position_key,
        'speaker_voice': selected_voice,
    }

    ic(f"Final state for template: result_image='{result_image_filename}', video='{video_filename_to_display}', error='{final_error_to_display}'")
    ic(f"Current values for form re-population: {current_values}")
    #original colors index6.html
    return render_template(
        'index6.html',
        fonts=current_fonts_list,
        all_speakers=supported_kokoro_voices,
        current_values=current_values,
        image_to_display=image_to_display_url,
        result_image_filename=result_image_filename,
        video_filename_to_display=video_filename_to_display,
        current_base_image_for_form=current_base_image_path_relative_to_static,
        error=final_error_to_display,
        balacoon_error=None
    )


@app.route('/results/<filename>')
def serve_result(filename):
    return send_from_directory(app.config['RESULTS_FOLDER'], filename)


@app.route('/join_four')
def join_four():
    # Ensure VIDEO_DIRECTORY exists and is readable
    if not os.path.isdir(VIDEO_DIRECTORY):
        flash(f"Video source directory not found: {VIDEO_DIRECTORY}")
        return render_template('join_four.html', video_files=[])
    #video_files = [f for f in os.listdir(VIDEO_DIRECTORY) if f.endswith('.mp4')]
    video_files = get_sorted_files_by_date(VIDEO_DIRECTORY, extensions=video_exts)
    ic(video_files)
    return render_template('join_four.html', video_files=video_files)


@app.route('/merge', methods=['POST'])
def merge():
    selected_order = {}
    for key, value in request.form.items():
        if key.startswith('order_'):
            video_filename = key.replace('order_', '')
            try:
                position = int(value)
                selected_order[position] = video_filename
            except ValueError:
                flash("Invalid position value submitted.")
                return redirect(url_for('join_four'))
    ic(selected_order)
    
    if not (4 <= len(selected_order.values()) <= 4 and len(set(selected_order.values())) == len(selected_order.values()) and all(1 <= pos <= len(selected_order) for pos in selected_order.keys())):
        flash("Please assign a unique position (1–4) to four different videos.")
        return redirect(url_for('join_four'))

    ordered_filenames = [selected_order[i] for i in sorted(selected_order.keys())]
    ic(ordered_filenames)

    clips = []
    final_clip = None
    try:
        for name in ordered_filenames:
            video_path = os.path.join(VIDEO_DIRECTORY, name)
            ic(video_path)
            if not os.path.exists(video_path):
                raise FileNotFoundError(f"Video file {name} not found.")
            clips.append(VideoFileClip(video_path))

        output_filename = f'merged_{uuid.uuid4().hex[:6]}.mp4'
        merged_video_path = os.path.join(app.config['RESULTS_FOLDER'], output_filename)

        final_clip = concatenate_videoclips(clips, method="compose")
        final_clip.write_videofile(merged_video_path, codec='libx264', audio_codec='aac')
    
    except Exception as e:
        flash(f"Error during merging or processing: {e}")
        ic(f"Error merging: {e}")
        traceback.print_exc()
        return redirect(url_for('join_four'))
    finally:
        for clip in clips:
            clip.close()
        if final_clip:
            final_clip.close()

    try:
        video_with_title_path = add_title_image(merged_video_path, hex_color="#A52A2A") # add_title_image returns path
        ic(f"Video with title: {video_with_title_path}")
        # Pass the relative path from 'static' for url_for
        final_video_relative_path = os.path.relpath(video_with_title_path, app.config['UPLOAD_FOLDER'])
        return render_template('index1.html', output_path=final_video_relative_path) # Ensure index1.html can display this
    except Exception as e:
        flash(f"Error adding title image: {e}")
        ic(f"Error adding title: {e}")
        traceback.print_exc()
        # Fallback to serving the merged video without title if title addition fails
        final_video_relative_path = os.path.relpath(merged_video_path, app.config['UPLOAD_FOLDER'])
        return render_template('index1.html', output_path=final_video_relative_path, error=f"Title addition failed: {e}")


@app.route('/video/<filename>')
def serve_video(filename): # Source videos for merging (if needed to be served directly)
    return send_from_directory(VIDEO_DIRECTORY, filename)

IMAGE_DIRECTORY = "./static/sized_images"
COMPUTER_IMAGE_DIRECTORY = "./static/computer_images"

# -------------------------------------------------
# Utility: Ensure images are resized to 512x768
# -------------------------------------------------
def ensure_resized(directory):
    """Check and resize all images in a directory to 512x768."""
    ic(f"Checking directory: {directory}")
    if not os.path.isdir(directory):
        ic(f"Directory not found: {directory}")
        return []

    resized_files = []
    for filename in os.listdir(directory):
        if not filename.lower().endswith(('.jpg', '.jpeg', '.png')):
            continue

        image_path = os.path.join(directory, filename)
        try:
            with Image.open(image_path) as img:
                width, height = img.size
                if (width, height) != (512, 768):
                    ic(f"Resizing {filename} from {width}x{height} → 512x768")
                    img = img.convert("RGB")  # ensure no alpha issues
                    img = img.resize((512, 768))
                    img.save(image_path, quality=95)
                else:
                    ic(f"Image already correct size: {filename}")
                resized_files.append(filename)
        except Exception as e:
            ic(f"Error processing {filename}: {e}")
            continue
    return resized_files

# -------------------------------------------------
#resize
def fix_image_before_ffmpeg(image_path):
    """
    Ensure image is 512x768, RGB, and in .jpg format for FFmpeg safety.
    Returns the new image path.
    """
    try:
        if not os.path.isfile(image_path):
            ic(f"File not found: {image_path}")
            return None

        with Image.open(image_path) as img:
            width, height = img.size
            ic(f"Original size: {width}x{height}")

            # Force RGB (remove alpha)
            img = img.convert("RGB")

            # Resize if not already 512x768
            if (width, height) != (512, 768):
                ic(f"Resizing {os.path.basename(image_path)} → 512x768")
                img = img.resize((512, 768))

            # Change extension to .jpg
            base, _ = os.path.splitext(image_path)
            new_path = base + ".jpg"

            # Save JPG with high quality
            img.save(new_path, "JPEG", quality=95)
            ic(f"Saved new JPG for FFmpeg: {new_path}")

            return new_path

    except Exception as e:
        ic(f"Error in fix_image_before_ffmpeg: {e}")
        return None
# -------------------------------------------------
# ROUTES
# -------------------------------------------------
@app.route('/computer_images', methods=['GET'])
def computer_images():
    """Show all images from the computer_images directory (resized)."""
    if not os.path.isdir(COMPUTER_IMAGE_DIRECTORY):
        flash(f"Image directory not found: {COMPUTER_IMAGE_DIRECTORY}")
        return render_template('get_images.html', image_files=[])

    image_files = ensure_resized(COMPUTER_IMAGE_DIRECTORY)
    return render_template('computer_images.html', image_files=image_files)

@app.route('/get_images', methods=['GET'])
def get_images():
    """Show all images from the images directory (resized)."""
    if not os.path.isdir(IMAGE_DIRECTORY):
        flash(f"Image directory not found: {IMAGE_DIRECTORY}")
        return render_template('get_images.html', image_files=[])

    image_files = ensure_resized(IMAGE_DIRECTORY)
    return render_template('get_images.html', image_files=image_files)


ALLOWED_AUDIO_EXTS = {'mp3'} 
ALLOWED_IMAGE_EXTS = {'jpg', 'jpeg', 'png'}

def allowed_file(filename, allowed_exts):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_exts


@app.route('/upload_media', methods=['GET', 'POST'])
def upload_media():
    mp3_dir = app.config['RESULTS_FOLDER']  # Source of MP3s
    if not os.path.isdir(mp3_dir):
        flash(f"MP3 source directory not found: {mp3_dir}")
        return render_template('upload_media.html', mp3_files=[])

    mp3_files = [f for f in os.listdir(mp3_dir) if f.lower().endswith('.mp3')]

    if request.method == 'POST':
        image_file = request.files.get('image')
        selected_mp3_filename = request.form.get('audio_filename')

        if not selected_mp3_filename:
            flash("No MP3 file selected from the list.")
            return redirect(url_for('upload_media'))

        source_mp3_path = os.path.join(mp3_dir, selected_mp3_filename)
        dest_mp3_path = os.path.join(app.config['UPLOAD_MEDIA'], 'use.mp3')  # Standardized name

        try:
            shutil.copy(source_mp3_path, dest_mp3_path)
            ic(f"Copied selected MP3 to: {dest_mp3_path}")
        except Exception as e:
            ic(f"Error copying MP3: {e}")
            flash(f"Error processing MP3 file: {e}")
            return redirect(url_for('upload_media'))

        # ---------------------------
        # IMAGE PROCESSING SECTION
        # ---------------------------
        if image_file and image_file.filename != '' and allowed_file(image_file.filename, ALLOWED_IMAGE_EXTS):
            image_savename = 'use.jpg'
            dest_image_path = os.path.join(app.config['UPLOAD_MEDIA'], image_savename)

            try:
                from PIL import Image
                img = Image.open(image_file.stream)

                # Convert to RGB (drop alpha channel)
                img = img.convert("RGB")

                # Resize to 512x768 (your standard)
                img = img.resize((512, 768))

                # Guarantee even dimensions for FFmpeg
                w, h = img.size
                even_w = w if w % 2 == 0 else w + 1
                even_h = h if h % 2 == 0 else h + 1
                if (even_w, even_h) != (w, h):
                    ic(f"Adjusting to even dimensions: {w}x{h} → {even_w}x{even_h}")
                    new_img = Image.new("RGB", (even_w, even_h), (0, 0, 0))
                    new_img.paste(img, (0, 0))
                    img = new_img

                # Save as JPG
                img.save(dest_image_path, "JPEG", quality=95)
                ic(f"Saved and converted image to: {dest_image_path}")

                flash("Media files processed successfully for avatar creation. You can now make the avatar.")
            except Exception as e:
                ic(f"Error saving image: {e}")
                flash(f"Error saving image file: {e}")
                return redirect(url_for('upload_media'))

        elif image_file and image_file.filename == '':
            flash("No image file selected for upload.")
            return redirect(url_for('upload_media'))
        else:
            flash(f"Invalid or missing image file. Please upload a valid image ({', '.join(ALLOWED_IMAGE_EXTS)}).")
            return redirect(url_for('upload_media'))

        return redirect(url_for('upload_media'))

    return render_template('upload_media.html', mp3_files=mp3_files)

@app.route('/make_avatar', methods=['GET'])
def make_avatar():
    try:
        #/home/jack/Desktop/effects/make_avatar.py
        script_path="/home/jack/Desktop/Jennifer_Youtube_Studio/static/Wav2Lip-master/makeavatar"
        result = subprocess.run(
        ['/home/jack/miniconda3/envs/PY39/bin/python', script_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True
        )
        mp4_file ="/home/jack/Desktop/Jennifer_Youtube_Studio/static/temp_exp/avatarX.mp4"
        return render_template('avatar.html', mp4_file=mp4_file)
    except subprocess.CalledProcessError as e:
        ic(e.stderr)
        mp4_file ="/home/jack/Desktop/Jennifer_Youtube_Studio/static/temp_exp/avatarX.mp4"
        return render_template('avatar.html', mp4_file=mp4_file)

@app.route('/avatar')
def avatar():
    try:
        #/home/jack/Desktop/effects/make_avatar.py
        script_path="/home/jack/Desktop/Jennifer_Youtube_Studio/static/Wav2Lip-master/makeavatar"
        result = subprocess.run(
        ['/home/jack/miniconda3/envs/PY39/bin/python', script_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True
        )
        mp4_file ="/home/jack/Desktop/Jennifer_Youtube_Studio/static/temp_exp/avatarX.mp4"
        return render_template('avatar.html', mp4_file=mp4_file)
    except subprocess.CalledProcessError as e:
        ic(e.stderr)
        mp4_file ="/home/jack/Desktop/Jennifer_Youtube_Studio/static/temp_exp/avatarX.mp4"
        return render_template('avatar.html', mp4_file=mp4_file)



@app.route('/convert', methods=['GET', 'POST'])
def convert():
    if request.method == 'POST':
        if 'audio' not in request.files:
            flash('No file part')
            return redirect(request.url)
        uploaded_file = request.files['audio']
        if uploaded_file.filename == '':
            flash('No selected file')
            return redirect(request.url)
        
        if uploaded_file:
            filename = secure_filename(uploaded_file.filename)
            input_path = os.path.join(CONVERT_UPLOAD_FOLDER, filename)
            uploaded_file.save(input_path)
            ic(f"Uploaded audio for conversion saved to: {input_path}")

            base_name = os.path.splitext(filename)[0]
            output_filename = f"{base_name}_{uuid.uuid4().hex[:6]}.mp3" # Unique name
            output_path = os.path.join(CONVERT_OUTPUT_FOLDER, output_filename)

            command = ['ffmpeg', '-y', '-i', input_path, '-vn', '-ar', '44100', '-ac', '2', '-b:a', '192k', output_path]
            ic(f"Running ffmpeg command: {' '.join(command)}")
            try:
                subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=60)
                ic(f"Conversion successful: {output_path}")
                session['download_mp3_relative'] = os.path.join(os.path.basename(CONVERT_OUTPUT_FOLDER), output_filename)
                copy_path = os.path.join("static/results", output_filename)
                ic(f"copy_path {copy_path}")
                shutil.copy(output_path, copy_path)
                return redirect(url_for('download_page')) 
            except subprocess.CalledProcessError as e:
                ic("FFmpeg error output:", e.stderr.decode())
                flash(f"Conversion failed: {e.stderr.decode()}")
            except subprocess.TimeoutExpired:
                ic("FFmpeg conversion timed out.")
                flash("Conversion process timed out.")
            except FileNotFoundError:
                ic("FFmpeg not found.")
                flash("Error: FFmpeg command not found. Please ensure it's installed and in PATH.")
            return redirect(request.url)
            
    return render_template_string('''
    <!doctype html>
    <title>Upload and Convert Audio</title>
    <body style="background-color:darkred;" >
    {% with messages = get_flashed_messages() %}
      {% if messages %}
        <ul class=flashes style="color: white; background-color: black; padding: 10px;">
        {% for message in messages %}
          <li>{{ message }}</li>
        {% endfor %}
        </ul>
      {% endif %}
    {% endwith %}
    <h1 style="color: #00ffff;">🎙️ Upload Audio (e.g., AAC, M4A, WAV, MP4 audio track) to Convert to MP3</h1>
    <form method=post enctype=multipart/form-data>
      <input type=file name=audio accept=".aac,.m4a,.wav,.mp4,.ogg,.flac">
      <input type=submit value="Upload and Convert">
    </form>
    </body>
    ''')

@app.route('/download_mp3') 
def download_page():
    file_path_in_static_relative = session.get('download_mp3_relative') 
    if not file_path_in_static_relative:
        flash("No file available for download or session expired.")
        return redirect(url_for('convert'))

    full_system_path = os.path.join(app.config['UPLOAD_FOLDER'], file_path_in_static_relative)
    if not os.path.exists(full_system_path):
        flash(f"File {os.path.basename(file_path_in_static_relative)} not found.")
        return redirect(url_for('convert'))
        
    return render_template_string(f'''
    <!doctype html>
    <title>MP3 Ready</title>
    <body style="background-color:darkred;" >
    <h2 style="color: #00ff99;">🎧 Your MP3 file is ready: {os.path.basename(file_path_in_static_relative)}</h2>
    <audio controls>
    <source src="{{{{ url_for('static', filename='{file_path_in_static_relative}') }}}}" type="audio/mpeg">
    Your browser does not support the audio element.
    </audio>
    <br><br>
    <a href="{{{{ url_for('static', filename='{file_path_in_static_relative}') }}}}" download>⬇️ Download MP3</a>
    <br><br>
    <a href="{{{{ url_for('convert') }}}}">🔁 Convert Another</a>
    </body>
    ''')

@app.route('/upload_image_simple', methods=['POST'])
def upload_file_simple():
    if 'imageFile' not in request.files:
        return 'No imageFile field in request', 400
    uploaded_file = request.files['imageFile']
    if uploaded_file.filename == '':
        return 'No file selected', 400
    
    if uploaded_file and allowed_file(uploaded_file.filename, ALLOWED_IMAGE_EXTS):
        filename = secure_filename(uploaded_file.filename)
        os.makedirs(app.config['USER_UPLOADS_FOLDER'], exist_ok=True)
        save_path = os.path.join(app.config['USER_UPLOADS_FOLDER'], filename)
        try:
            uploaded_file.save(save_path)
            return f'File {filename} uploaded successfully to {app.config["USER_UPLOADS_FOLDER"]}'
        except Exception as e:
            ic(f"Error saving simple upload: {e}")
            return f"Error saving file: {e}", 500
    else:
        return 'Invalid file type', 400


#--------------------
def add_frame_overlay(image_path, frame_path):
    background = Image.open(image_path).convert("RGBA")
    overlay = Image.open(frame_path).convert("RGBA")
    overlay = overlay.resize(background.size, Image.LANCZOS)
    combined = Image.alpha_composite(background, overlay)
    return combined

#--------------------
def create_temp_images_with_frame(image_paths, frame_path):
    temp_dir = 'temp_frames'
    os.makedirs(temp_dir, exist_ok=True)
    temp_files = []
    for i, img_path in enumerate(image_paths):
        combined_img = add_frame_overlay(img_path, frame_path)
        temp_path = os.path.join(temp_dir, f"temp_frame_{i}.png")
        combined_img.save(temp_path)
        temp_files.append(temp_path)
        ic(f"Created: {temp_path}")
    return temp_files, temp_dir

#--------------------
def create_video_with_audio(image_paths, audio_path, output_path, buffer_sec=1.0):
    ic("Starting video creation...")

    frame_path = "static/assets/frame.png"
    temp_images, temp_dir = [], ''
    audio, padded_audio, video, final_video = None, None, None, None
    try:
        audio = AudioFileClip(audio_path)
        original_duration = audio.duration
        ic(f"Original audio duration: {original_duration:.2f}s")

        silence = AudioClip(lambda t: [0,0], duration=0.25, fps=audio.fps)
        padded_audio = concatenate_audioclips([silence, audio, silence])
        padded_audio_duration = padded_audio.duration
        ic(f"Padded audio duration: {padded_audio_duration:.2f}s")

        temp_images, temp_dir = create_temp_images_with_frame(image_paths, frame_path)
        num_images = len(temp_images)

        total_video_duration = padded_audio_duration + buffer_sec
        ic(f"Total video duration with buffer: {total_video_duration:.2f}s")

        image_duration = total_video_duration / num_images
        ic(f"Each image duration: {image_duration:.4f}s")

        clips = [ImageClip(img).set_duration(image_duration) for img in temp_images]
        
        video = concatenate_videoclips(clips, method="compose")
        ic(f"Concatenated video duration: {video.duration:.4f}s")

        final_video = video.set_audio(padded_audio).set_fps(24)
        final_video.write_videofile(output_path, codec="libx264", audio_codec="aac")

        ic(f"Saved final video as: {output_path}")

    finally:
        if audio: audio.close()
        if padded_audio: padded_audio.close()
        if video: video.close()
        if final_video: final_video.close()
        if temp_dir and os.path.isdir(temp_dir):
            shutil.rmtree(temp_dir)
            ic(f"Deleted temp directory: {temp_dir}")

def static_dir():
    image_dir = "static/images/newai"
    if not os.path.isdir(image_dir):
        return []
    image_files=glob.glob(os.path.join(image_dir, "*.jpg"))
    return image_files


#--------------------
@app.route("/generate_video", methods=["GET", "POST"])
def generate_video():
    if request.method == "POST":
        image_dir = request.form.get("image_dir")
        audio_path = request.form.get("audio_path")

        if not image_dir or not os.path.exists(image_dir):
            return f"<h2>Image folder not found or not specified.</h2>"

        if not audio_path or not os.path.isfile(audio_path):
            return f"<h2>Audio file not found or not specified.</h2>"

        image_files = [f for f in os.listdir(image_dir) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
        if len(image_files) < 10:
            return f"<h2>Need at least 10 images in '{image_dir}'. Found {len(image_files)}.</h2>"

        selected = random.sample(image_files, 10)
        selected_paths = [os.path.join(image_dir, img) for img in selected]
        ic("Selected images:", selected_paths)

        output_filename = f"{uuid.uuid4().hex[:8]}.mp4"
        output_path = os.path.join("static/results", output_filename)

        create_video_with_audio(selected_paths, audio_path, output_path)

        return render_template("generate_video.html", video_url=url_for('serve_result', filename=output_filename))

    return render_template("generate_video.html", video_url=None, image_files=static_dir())

#--------------------
@app.route("/10vid", methods=["GET"])
def video_form():
    files = os.listdir(PROJECT_DIR)
    mp3s = [f for f in files if f.lower().endswith(".mp3")]
    jpgs = [f for f in files if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    mp3s.sort()
    jpgs.sort()
    return render_template("10vid.html", mp3s=mp3s, jpgs=jpgs)

#--------------------

@app.route("/make10vid", methods=["POST"])
def create_video():
    mp3_file = request.form.get("mp3")
    img_list = request.form.getlist("img")

    if not mp3_file or not img_list:
        return render_template_string("<p class='error'>Missing MP3 or images.</p>")

    if len(img_list) != 10:
        return render_template_string("<p class='error'>You must select exactly 10 images.</p>")

    mp3_path = os.path.join(PROJECT_DIR, mp3_file)
    if not os.path.isfile(mp3_path):
        return render_template_string(f"<p class='error'>MP3 file not found: {mp3_file}</p>")

    for img in img_list:
        if not os.path.isfile(os.path.join(PROJECT_DIR, img)):
            return render_template_string(f"<p class='error'>Image not found: {img}</p>")

    # Process audio
    audio = AudioFileClip(mp3_path)
    silence = AudioClip(lambda t: [0,0], duration=0.5, fps=44100)
    full_audio = concatenate_audioclips([silence, audio, silence])
    total_duration = full_audio.duration
    ic(total_duration)

    # Build image sequence
    img_duration = total_duration / 10
    clips = []
    for img in img_list:
        img_path = os.path.join(PROJECT_DIR, img)
        clip = ImageClip(img_path).set_duration(img_duration)
        clips.append(clip)

    video = concatenate_videoclips(clips, method="compose").set_audio(full_audio)
    filename = f"{uuid.uuid4().hex}.mp4"
    output_path = os.path.join(PROJECT_DIR, filename)
    ic(output_path)

    video.write_videofile(output_path, codec="libx264", audio_codec="aac", fps=24)
    file_path= add_titleimage(output_path, hex_color="#A52A2A")
    ic(file_path)
    
    # Clean up clips
    audio.close()
    full_audio.close()
    for clip in clips:
        clip.close()
    video.close()
    
    return render_template_string(f"""
    <body style='background:black; color:white; font-family:sans-serif'>
    <h2>✅ Video Created</h2>
    <p>Original Merged Video: <a href="{url_for('serve_processed', filename=filename)}" target="_blank">{filename}</a></p>
    <p>Final Titled Video: <a href="{url_for('serve_processed', filename=os.path.basename(file_path))}" target="_blank">{os.path.basename(file_path)}</a></p>
    </body>
    """)

#--------------------
def crop_center_top(image, crop_width=500, crop_height=500):
    img_width, img_height = image.size
    left = (img_width - crop_width) // 2
    top = 0
    right = left + crop_width
    bottom = crop_height
    return image.crop((left, top, right, bottom))

@app.route('/size_paste', methods=['GET', 'POST'])
def size_paste():
    processed_files = []

    if request.method == 'POST':
        uploaded_files = request.files.getlist('image')
        for file in uploaded_files:
            if file and file.filename:
                filename = secure_filename(file.filename)
                input_path = os.path.join(PROJECT_DIR, filename)
                file.save(input_path)

                try:
                    with Image.open(input_path).convert('RGBA') as image:
                        image = image.resize((512, 512), Image.LANCZOS)
                        imagen = crop_center_top(image, crop_width=470, crop_height=470)
                        
                        canvas = Image.new('RGBA', (512, 768), (0, 0, 0, 255))
                        x_offset = (512 - 470) // 2
                        y_offset = 0
                        canvas.paste(imagen, (x_offset, y_offset), imagen)

                        output_filename = f"pasted_{filename}"
                        output_path = os.path.join(PROJECT_DIR, output_filename)

                        if output_filename.lower().endswith(('.jpg', '.jpeg')):
                            canvas.convert('RGB').save(output_path)
                        else:
                            canvas.save(output_path)

                        processed_files.append(output_filename)
                        ic(f"Processed: {output_filename}")
                except Exception as e:
                    ic(f"Error processing image {filename}: {e}")

    return render_template('size_paste.html', processed_files=processed_files)

@app.route('/processed/<filename>')
def serve_processed(filename):
    return send_from_directory(PROJECT_DIR, filename)

#--------------------

# -------------------------------
# CONFIGURATION
# -------------------------------
COMPUTER_IMAGE_DIRECTORY = os.path.join('static', 'computer_images')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

# Ensure upload directory exists
if not os.path.exists(COMPUTER_IMAGE_DIRECTORY):
    os.makedirs(COMPUTER_IMAGE_DIRECTORY)
    ic(f"Created upload directory: {COMPUTER_IMAGE_DIRECTORY}")

app.config['COMPUTER_IMAGE_DIRECTORY'] = COMPUTER_IMAGE_DIRECTORY

# -------------------------------
# HELPER FUNCTION
# -------------------------------
def allowed_files(filename):
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# -------------------------------
# ROUTE: UPLOAD COMPUTER IMAGE
# -------------------------------
@app.route("/upload_computer_image", methods=["GET", "POST"])
def upload_computer_image():
    ic("Entered /upload_computer_image route")

    if request.method == "POST":
        ic("POST request received")

        if 'file' not in request.files:
            ic("No file part in request")
            return "No file part in request.", 400

        file = request.files['file']

        if file.filename == '':
            ic("No file selected for upload")
            return "No file selected.", 400

        if file and allowed_files(file.filename):
            filename = secure_filename(file.filename)
            save_path = os.path.join(app.config['COMPUTER_IMAGE_DIRECTORY'], filename)
            file.save(save_path)
            ic(f"Saved uploaded file: {save_path}")

            if not os.path.isdir(COMPUTER_IMAGE_DIRECTORY):
                flash(f"Image directory not found: {COMPUTER_IMAGE_DIRECTORY}")
                return render_template('get_images.html', image_files=[])
            image_files = [f for f in os.listdir(COMPUTER_IMAGE_DIRECTORY) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

            return render_template('computer_images.html', image_files=image_files)
        else:
            ic("Invalid file type")
            return "Invalid file type. Allowed: png, jpg, jpeg, gif", 400

    # Simple HTML upload form
    return render_template_string('''
    <!doctype html>
    <html>
    <head><title>Upload Image</title></head>
    <body style="font-family:sans-serif;">
        <h2>Upload a Computer Image</h2>
        <form method="POST" enctype="multipart/form-data">
            <input type="file" name="file" accept="image/*" required>
            <input type="submit" value="Upload">
        </form>
    </body>
    </html>
    ''')

#--------
@app.route("/join", methods=["GET", "POST"])
def join_image_audio():
    """Display selectable images and audios, and create joined MP4 on submit."""
    if request.method == "POST":
        image_filename = request.form.get("image")
        audio_filename = request.form.get("audio")

        if not image_filename or not audio_filename:
            flash("Please select both an image and an audio file.")
            return redirect(url_for("join_image_audio"))

        ic(f"Selected image: {image_filename}")
        ic(f"Selected audio: {audio_filename}")

        image_path = os.path.join(VIDEO_DIRECTORY, image_filename)
        audio_path = os.path.join(UPLOAD_AUDIO, audio_filename)

        uuid_name = f"{uuid.uuid4().hex[:8]}.mp4"
        output_path = os.path.join(VIDEO_DIRECTORY, uuid_name)
        ic(f"Output file will be: {output_path}")

        try:
            # Load and extend audio with 0.25s silence at start and end
            main_audio = AudioFileClip(audio_path)
            silence = AudioClip(lambda t: 0, duration=0.25).set_fps(main_audio.fps)
            full_audio = concatenate_audioclips([silence, main_audio, silence])
            ic(f"Audio duration (with silence): {full_audio.duration}")

            # Create image clip with audio
            image = ImageClip(image_path, duration=full_audio.duration)
            video = image.set_audio(full_audio).set_duration(full_audio.duration)
            video = video.resize(height=720).set_position("center")

            # Write video to file
            video.write_videofile(output_path, fps=24, codec="libx264", audio_codec="aac")

            ic("Video created successfully.")
            return render_template("join_result.html", video_filename=uuid_name)

        except Exception as e:
            ic(f"Error joining image and audio: {e}")
            flash(f"An error occurred while creating the video: {e}")
            return redirect(url_for("join_image_audio"))

    # GET method: list available media
    images = get_sorted_files_by_date(VIDEO_DIRECTORY, image_exts)
    audios = get_sorted_files_by_date(UPLOAD_AUDIO, audio_exts)
    ic(f"Available images: {len(images)} | Available audios: {len(audios)}")

    return render_template("join.html", images=images, audios=audios)
#-------------



BASE_DIR = os.path.abspath(os.path.dirname(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
OVERLAY_DIR = os.path.join(STATIC_DIR, "overlays")
RESULT_DIR = os.path.join(STATIC_DIR, "results")
DATA_FILE = os.path.join(BASE_DIR, "overlays.json")

for d in [STATIC_DIR, UPLOAD_DIR, OVERLAY_DIR, RESULT_DIR]:
    os.makedirs(d, exist_ok=True)

if not os.path.exists(DATA_FILE):
    with open(DATA_FILE, "w") as f:
        json.dump({}, f)

HTML = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Overlay Studio</title>
<style>
body { background:#1e1e1e; color:white; font-family:Arial; text-align:center; }
img.thumb { width:160px; margin:8px; border:3px solid #444; border-radius:6px; cursor:pointer; transition:0.3s; }
img.thumb:hover { border-color:#00ffff; transform:scale(1.05); }
#canvas-container { position:relative; display:inline-block; margin-top:20px; }
.overlay { position:absolute; cursor:move; z-index:10; }
button { background:#00ffff; color:black; border:none; padding:10px 20px; border-radius:5px; margin:5px; cursor:pointer; font-weight:bold; }
button:hover { background:white; }
</style>
</head>
<body>
<h1>Overlay Studio</h1>

<form action="/upload" method="post" enctype="multipart/form-data">
    <input type="file" name="image" accept="image/*" required>
    <button type="submit">Upload Base Image</button>
</form>

<form action="/upload_" method="post" enctype="multipart/form-data">
    <input type="file" name="" accept="image/*" required>
    <button type="submit">Upload Overlay</button>
</form>

<h2>Base Images</h2>
<div id="images">
{% for f in base_images %}
  <img src="/static/uploads/{{f}}" class="thumb" onclick="selectBase('{{f}}')">
{% endfor %}
</div>

<div id="canvas-container"></div>

<script>
let baseName = null;
let sData = [];

function selectBase(name){
  baseName = name;
  document.getElementById('canvas-container').innerHTML =
  `<img id='base' src='/static/uploads/${name}'><div id='Zone'></div><br>
  <button onclick='saveResult()'>Save Result</button><br><h3>Choose Overlay</h3><div id='ovlist'></div>`;
  fetch('/list_s').then(r=>r.json()).then(list=>{
    let odiv=document.getElementById('ovlist');
    odiv.innerHTML='';
    list.forEach(f=>{
      let i=document.createElement('img');
      i.src='/static/s/'+f;
      i.className='thumb';
      i.onclick=()=>addOverlay(f);
      odiv.appendChild(i);
    });
  });
}

function addOverlay(fname){
  let ov=document.createElement('img');
  ov.src='/static/s/'+fname;
  ov.className='overlay';
  ov.style.left='10px';
  ov.style.top='10px';
  ov.onload=()=>{ov.style.width=ov.naturalWidth+'px'; ov.style.height=ov.naturalHeight+'px';};
  ov.onmousedown=startDrag;
  document.getElementById('canvas-container').appendChild(ov);
  overlaysData.push({file:fname,x:10,y:10});
}

let drag=null, startX=0, startY=0, origX=0, origY=0;
function startDrag(e){
  drag=e.target;
  startX=e.clientX;
  startY=e.clientY;
  origX=parseInt(drag.style.left);
  origY=parseInt(drag.style.top);
  document.onmousemove=dragging;
  document.onmouseup=stopDrag;
}
function dragging(e){
  if(!drag) return;
  drag.style.left=(origX+e.clientX-startX)+'px';
  drag.style.top=(origY+e.clientY-startY)+'px';
}
function stopDrag(e){
  if(drag){
    overlaysData.forEach(o=>{
      if(o.file==drag.src.split('/').pop()){
        o.x=parseInt(drag.style.left);
        o.y=parseInt(drag.style.top);
      }
    });
  }
  drag=null;
  document.onmousemove=null;
  document.onmouseup=null;
}

function saveResult(){
  fetch('/save_overlay',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({base:baseName,overlays:overlaysData})
  }).then(r=>r.json()).then(d=>{
    alert('Saved '+d.result);
  });
}
</script>
</body>
</html>
"""

@app.route("/addlogo")
def addlogo():
    base_images = [f for f in os.listdir(UPLOAD_DIR) if f.lower().endswith((".jpg",".png"))]
    ic(f"Loaded base images: {base_images}")
    return render_template_string(HTML, base_images=base_images)

@app.route("/upload", methods=["POST"])
def upload_base():
    file = request.files["image"]
    ext = os.path.splitext(file.filename)[1].lower() or ".png"
    fname = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(UPLOAD_DIR, fname)
    Image.open(file).convert("RGBA").save(path)
    ic(f"Uploaded base {fname}")
    return redirect('/addlogo')

@app.route("/upload_overlay", methods=["POST"])
def upload_overlay():
    file = request.files["overlay"]
    ext = os.path.splitext(file.filename)[1].lower() or ".png"
    fname = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(OVERLAY_DIR, fname)
    Image.open(file).convert("RGBA").save(path)
    ic(f"Uploaded overlay {fname}")
    return redirect('/addlogo')

@app.route("/list_overlays")
def list_overlays():
    overlays = [f for f in os.listdir(OVERLAY_DIR) if f.lower().endswith((".png",".jpg"))]
    ic(f"Overlays available: {overlays}")
    return jsonify(overlays)

@app.route("/save_overlay", methods=["POST"])
def save_overlay():
    data = request.get_json()
    base_name = data["base"]
    overlays = data["overlays"]
    base_path = os.path.join(UPLOAD_DIR, base_name)
    base = Image.open(base_path).convert("RGBA")

    for o in overlays:
        ov_path = os.path.join(OVERLAY_DIR, o["file"])
        ov_img = Image.open(ov_path).convert("RGBA")
        base.alpha_composite(ov_img, (o["x"], o["y"]))

    result_name = f"{uuid.uuid4().hex}.png"
    result_path = os.path.join(RESULT_DIR, result_name)
    base.save(result_path)
    ic(f"Saved result {result_name}")

    with open(DATA_FILE) as f:
        db = json.load(f)
    db.setdefault(base_name, []).append({
        "overlays": overlays,
        "result": result_name,
        "saved_at": datetime.utcnow().isoformat()
    })
    with open(DATA_FILE,"w") as f:
        json.dump(db, f, indent=2)

    return jsonify({"status":"ok","result":result_name})
# --------- adding the trim functions --------------

@app.route("/trim")
def trim():
    return INDEX_HTML


# --------------------------------------------------
# HTML PAGE (your same HTML with thumbnail support)
# --------------------------------------------------
INDEX_HTML = r"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>LAN Timeline Editor (FFmpeg)</title>
  <style>
    body{font-family: Arial;background:#121212;color:#eee;margin:0;padding:18px}
    .panel{background:#1b1b1b;padding:12px;border-radius:8px;margin-bottom:12px}
    .videos{display:flex;flex-wrap:wrap;gap:12px}
    .video-card{width:220px;background:#222;padding:8px;border-radius:6px}
    .timeline{background:#111;padding:8px;border-radius:6px;min-height:120px}
    .clip-row{display:flex;gap:8px;align-items:center;margin:6px 0;flex-wrap:wrap}
    label{display:block;margin-bottom:6px}
    input[type=file]{display:block;margin-bottom:8px}
    button{background:#2b7;border:none;padding:8px 10px;border-radius:6px;cursor:pointer}
    .danger{background:#c55}
    .muted{color:#aaa;font-size:0.9em}
  </style>
</head>

<body>
<h2>LAN Timeline Editor — FFmpeg</h2>
<a href="/">HOME</a>
<div class="panel">
  <h3>Upload a video</h3>
  <form id="uploadForm">
    <input type="file" id="fileInput" name="file" accept="video/*" />
    <button type="submit">Upload</button>
  </form>
  <div id="uploadStatus" class="muted"></div>
</div>

<div class="panel">
  <h3>Available Videos & Clips</h3>
  <div id="videos" class="videos"></div>
</div>

<div class="panel">
  <h3>Timeline</h3>
  <div class="timeline" id="timeline"></div>
</div>

<script>
async function api(path, opts){ const r = await fetch(path, opts); return r.json(); }

async function refreshVideos(){
  const data = await api('/videos');
  const wrap = document.getElementById('videos');
  wrap.innerHTML = '';

  data.videos.forEach(v=>{
    const card = document.createElement('div');
    card.className='video-card';

    let src = '';
    let thumb = '';

    if(v.location === 'uploads'){
      src = `/static/uploads/${encodeURIComponent(v.filename)}`;
      thumb = `/static/thumbs/${encodeURIComponent(v.thumb)}`;
    } else if(v.location === 'clips'){
      src = `/static/clips/${encodeURIComponent(v.filename)}`;
      thumb = `/static/thumbs/${encodeURIComponent(v.thumb)}`;
    } else {
      src = `/static/audio/${encodeURIComponent(v.filename)}`;
    }

    let mediaHTML = '';
    if(v.location === 'audio'){
      mediaHTML = `<audio src="${src}" controls style="width:200px"></audio>`;
    } else {
      mediaHTML = `
        <video 
          width="200"
          controls
          muted
          playsinline
          preload="metadata"
          poster="${thumb}"
          src="${src}">
        </video>`;
    }

    card.innerHTML = `
      <div style="font-size:0.85em;word-break:break-all">${v.filename}</div>
      ${mediaHTML}
      <div class="muted">${v.location}</div>
    `;

    wrap.appendChild(card);
  });
}

window.onload = ()=>{
  refreshVideos();
  document.getElementById("uploadForm").addEventListener("submit", async ev=>{
    ev.preventDefault();
    const f = document.getElementById('fileInput').files[0];
    if(!f){ alert("Pick a file"); return; }

    let fd = new FormData();
    fd.append("file", f);

    let r = await fetch("/upload", { method:"POST", body: fd });
    let j = await r.json();
    document.getElementById("uploadStatus").textContent = JSON.stringify(j);

    refreshVideos();
  });
}
</script>
</body>
</html>
"""

# --------------------------------------------------
# VIDEO THUMBNAIL CREATION
# --------------------------------------------------
def create_thumbnail(video_path, output_thumb):
    """
    Creates a JPG thumbnail at 10% into the video.
    If video is 60s long → captures frame at 6 seconds.
    """
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-i", video_path,
            "-vf", "thumbnail,scale=320:-1",
            "-frames:v", "1",
            output_thumb
        ]
        ic("FFmpeg thumb cmd:", cmd)
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        ic("Thumbnail error:", e)
        return False

# --------------------------------------------------
# ROUTES
# --------------------------------------------------


@app.route("/static/<path:path>")
def static_files(path):
    return send_from_directory("static", path)

@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("file")
    if not file:
        return jsonify({"ok": False, "error": "No file"})

    filename = secure_filename(file.filename)
    save_path = os.path.join(UPLOADS, filename)
    file.save(save_path)
    ic("Uploaded:", save_path)

    # Create thumbnail
    thumb_name = filename + ".jpg"
    thumb_path = os.path.join(THUMBS, thumb_name)
    create_thumbnail(save_path, thumb_path)

    return jsonify({"ok": True, "filename": filename, "thumb": thumb_name})

@app.route("/videos")
def list_videos():
    vids = []

    # UPLOADS
    for f in os.listdir(UPLOADS):
        if f.lower().endswith((".mp4", ".mov", ".mkv", ".avi")):
            vids.append({
                "filename": f,
                "thumb": f + ".jpg",
                "location": "uploads",
            })

    # CLIPS
    for f in os.listdir(CLIPS):
        if f.lower().endswith((".mp4", ".mov", ".mkv", ".avi")):
            vids.append({
                "filename": f,
                "thumb": f + ".jpg",
                "location": "clips",
            })

    # AUDIO
    for f in os.listdir(AUDIO):
        if f.lower().endswith((".mp3", ".wav")):
            vids.append({
                "filename": f,
                "thumb": "",
                "location": "audio",
            })

    return jsonify({"videos": vids})
#!/usr/bin/env python3
"""
Flask Timeline Editor (FFmpeg) — corrected to use static/ directories and keep the same /* endpoints.

Features:
- static/uploads, static/clips, static/audio, static/output are created automatically
- Upload from phone over LAN
- Create precise clips using ffmpeg (video-only or with audio)
- Timeline JSON UI that posts to /export_video, /export_audio, /mux_audio
- Create silence mp3 via ffmpeg lavfi anullsrc
- Uses icecream.ic for debug (no logging)
- All files served from /static/... so browser accesses them directly
- Keep original API route names so existing integrations continue to work

Run:
    python3 this_file.py
Open from phone on the same LAN: http://<your-pc-ip>:5000
"""
import os
import uuid
import subprocess
from datetime import datetime
from flask import (
    Flask, request, jsonify, render_template_string, send_from_directory
)
from icecream import ic

# ----------------------------
# Configuration (static paths)
# ----------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
CLIP_DIR = os.path.join(STATIC_DIR, "clips")
AUDIO_DIR = os.path.join(STATIC_DIR, "audio")
OUT_DIR = os.path.join(STATIC_DIR, "output")

ALLOWED_VIDEO_EXTS = {"mp4", "mov", "mkv", "avi", "webm", "3gp"}
ALLOWED_AUDIO_EXTS = {"mp3", "wav", "m4a", "aac"}

for d in (STATIC_DIR, UPLOAD_DIR, CLIP_DIR, AUDIO_DIR, OUT_DIR):
    os.makedirs(d, exist_ok=True)

ic("Static dirs ready:", UPLOAD_DIR, CLIP_DIR, AUDIO_DIR, OUT_DIR)

#app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024 * 1024  # 6GB upload cap

# ----------------------------
# Utilities
# ----------------------------
def secure_filename(fn: str) -> str:
    keep = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
    return ''.join(c if c in keep else '_' for c in fn)

def ext_of(fn: str) -> str:
    return os.path.splitext(fn)[1].lower().lstrip('.')

def run_ffmpeg(cmd: list):
    """Run ffmpeg/ffprobe command and return (rc, stdout+stderr)"""
    ic("FFMPEG CMD:", ' '.join(cmd))
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        ic('rc', proc.returncode)
        ic('stderr', proc.stderr[:400])
        return proc.returncode, proc.stdout + proc.stderr
    except Exception as e:
        ic('ffmpeg exception', e)
        return 1, str(e)

# ----------------------------
# HTML / UI (single-file)
# ----------------------------
'''
INDEX_HTML = r"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>LAN Timeline Editor (FFmpeg)</title>
  <style>
    body{font-family: Arial, sans-serif;background:#121212;color:#eee;margin:0;padding:18px}
    .panel{background:#1b1b1b;padding:12px;border-radius:8px;margin-bottom:12px}
    .videos{display:flex;flex-wrap:wrap;gap:12px}
    .video-card{width:220px;background:#222;padding:8px;border-radius:6px}
    .timeline{background:#111;padding:8px;border-radius:6px;min-height:120px}
    .clip-row{display:flex;gap:8px;align-items:center;margin:6px 0;flex-wrap:wrap}
    label{display:block;margin-bottom:6px}
    input[type=file]{display:block;margin-bottom:8px}
    button{background:#2b7;border:none;padding:8px 10px;border-radius:6px;cursor:pointer}
    .danger{background:#c55}
    .muted{color:#aaa;font-size:0.9em}
  </style>
</head>
<body>
  <h2>LAN Timeline Editor — FFmpeg (static/* structure)</h2>

  <div class="panel">
    <h3>Upload a video from your phone</h3>
    <form id="uploadForm">
      <input type="file" id="fileInput" name="file" accept="video/*" />
      <button type="submit">Upload</button>
    </form>
    <div id="uploadStatus" class="muted"></div>
  </div>

  <div class="panel">
    <h3>Available Videos & Clips</h3>
    <div id="videos" class="videos"></div>
  </div>

  <div class="panel">
    <h3>Timeline (add clips below)</h3>
    <div class="timeline" id="timeline"></div>
    <div style="margin-top:8px">
      <button id="exportVideo">Export joined VIDEO (no sound)</button>
      <button id="exportAudio">Export joined AUDIO</button>
      <button id="muxAudio">Mux latest audio into latest video</button>
    </div>
  </div>

  <div class="panel">
    <h3>Create silence (mp3)</h3>
    <label>Duration seconds: <input id="silenceDuration" type="number" value="3" min="0.1" step="0.1" /></label>
    <button id="makeSilence">Create Silence MP3</button>
    <div id="silenceStatus" class="muted"></div>
  </div>

<script>
async function api(path, opts){ const res = await fetch(path, opts); return res.json(); }

async function refreshVideos(){
  const data = await api('/videos');
  const wrap = document.getElementById('videos'); wrap.innerHTML='';
  data.videos.forEach(v=>{
    const card = document.createElement('div'); card.className='video-card';
    let src = '';
    let mediaHTML = '';
    const isVideo = v.location === 'uploads' || v.location === 'clips';

    if (v.location === 'uploads') {
      src = `/static/uploads/${encodeURIComponent(v.filename)}`;
    } else if (v.location === 'clips') {
      src = `/static/clips/${encodeURIComponent(v.filename)}`;
    } else if (v.location === 'audio') {
      src = `/static/audio/${encodeURIComponent(v.filename)}`;
    }

    if (isVideo) {
      mediaHTML = `<video src="${src}" width="200" controls muted playsinline></video>`;
    } else { // audio
      mediaHTML = `<audio src="${src}" controls style="width:200px"></audio>`;
    }

    card.innerHTML = `
      <div style="font-size:0.85em;word-break:break-all">${v.filename}</div>
      ${mediaHTML}
      <div class="muted">${v.location}</div>
      <div style="margin-top:6px">
        <button onclick="addToTimeline('${v.filename}','${v.location}')">Add to timeline</button>
        ${isVideo ? `<button onclick="createClipPrompt('${v.filename}','${v.location}')">Create clip</button>` : ''}
        ${isVideo ? `<button onclick="extractAudio('${v.filename}','${v.location}')">Extract Audio</button>` : ''}
      </div>
    `;
    wrap.appendChild(card);
  });
}

let timeline = []; // {id, filename, location, start, end, label}

function redrawTimeline(){
  const t = document.getElementById('timeline'); t.innerHTML='';
  timeline.forEach((c, idx)=>{
    const row = document.createElement('div'); row.className='clip-row';
    row.innerHTML = `
      <div style="min-width:240px"><strong>${c.label||c.filename}</strong><div class="muted">${c.location}</div></div>
      <div>Start: <input type="number" value="${c.start}" step="0.1" onchange="updateClip(${idx}, 'start', this.value)" /></div>
      <div>End: <input type="number" value="${c.end}" step="0.1" onchange="updateClip(${idx}, 'end', this.value)" /></div>
      <div><button onclick="moveClip(${idx}, -1)">◀</button><button onclick="moveClip(${idx},1)">▶</button></div>
      <div><button onclick="removeClip(${idx})" class="danger">Delete</button></div>
    `;
    t.appendChild(row);
  });
}

function updateClip(i, key, val){ timeline[i][key] = parseFloat(val); redrawTimeline(); }
function moveClip(i, dir){ const newIdx = i+dir; if(newIdx<0||newIdx>=timeline.length) return; const item=timeline.splice(i,1)[0]; timeline.splice(newIdx,0,item); redrawTimeline(); }
function removeClip(i){ timeline.splice(i,1); redrawTimeline(); }

function addToTimeline(filename, location){ timeline.push({id:crypto.randomUUID(), filename, location, start:0, end:5, label: filename}); redrawTimeline(); }

async function createClipPrompt(filename, location){
  const s = prompt('start seconds (e.g. 12.3)', '0'); if(s===null) return;
  const e = prompt('end seconds (e.g. 18.5)', '5'); if(e===null) return;
  const res = await api('/clip', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ filename, start:parseFloat(s), end:parseFloat(e), video_only:true, location }) });
  alert(JSON.stringify(res));
  await refreshVideos();
}

async function extractAudio(filename, location){
  const res = await api('/extract_audio', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ filename, location }) });
  alert(JSON.stringify(res));
  if (res.ok) {
    await refreshVideos();
  }
}

async function exportJoinedVideo(){
  document.getElementById('exportVideo').disabled=true;
  const res = await api('/export_video', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ timeline }) });
  document.getElementById('exportVideo').disabled=false;
  if(res.ok){
    window.open(`/static/output/${res.output}`);
  } else alert(JSON.stringify(res));
}

async function exportJoinedAudio(){
  document.getElementById('exportAudio').disabled=true;
  const res = await api('/export_audio', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ timeline }) });
  document.getElementById('exportAudio').disabled=false;
  if(res.ok){
    window.open(`/static/output/${res.output}`);
  } else alert(JSON.stringify(res));
}

async function muxLastAudioIntoLastVideo(){
  const res = await api('/mux_audio', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ timeline }) });
  if(res.ok) window.open(`/static/output/${res.output}`);
  else alert(JSON.stringify(res));
}

window.addEventListener('load', ()=>{
  refreshVideos();
  document.getElementById('uploadForm').addEventListener('submit', async ev=>{
    ev.preventDefault(); const f = document.getElementById('fileInput').files[0];
    if(!f) return alert('pick a file');
    const fd = new FormData(); fd.append('file', f);
    const r = await fetch('/upload', { method:'POST', body:fd });
    const j = await r.json(); document.getElementById('uploadStatus').textContent = JSON.stringify(j);
    await refreshVideos();
  });
  document.getElementById('exportVideo').addEventListener('click', exportJoinedVideo);
  document.getElementById('exportAudio').addEventListener('click', exportJoinedAudio);
  document.getElementById('muxAudio').addEventListener('click', muxLastAudioIntoLastVideo);
  document.getElementById('makeSilence').addEventListener('click', async ()=>{
    const d = parseFloat(document.getElementById('silenceDuration').value)||0;
    const res = await api('/silence', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ duration:d }) });
    document.getElementById('silenceStatus').textContent = JSON.stringify(res);
    await refreshVideos();
  });
});
</script>
</body>
</html>
"""
'''
# ----------------------------
# API endpoints (kept same as before)
# ----------------------------
@app.route('/videos')
def videos():
    """List uploaded and clip videos for UI (returns which folder they belong to)."""
    vids = []
    # uploads
    for fn in sorted(os.listdir(UPLOAD_DIR)):
        if ext_of(fn) in ALLOWED_VIDEO_EXTS:
            path = os.path.join(UPLOAD_DIR, fn)
            vids.append({'filename': fn, 'size': os.path.getsize(path), 'mtime': os.path.getmtime(path), 'location': 'uploads'})
    # clips
    for fn in sorted(os.listdir(CLIP_DIR)):
        if ext_of(fn) in ALLOWED_VIDEO_EXTS:
            path = os.path.join(CLIP_DIR, fn)
            vids.append({'filename': fn, 'size': os.path.getsize(path), 'mtime': os.path.getmtime(path), 'location': 'clips'})
    # audio files (in audio dir) also present as possible timeline items
    for fn in sorted(os.listdir(AUDIO_DIR)):
        if ext_of(fn) in ALLOWED_AUDIO_EXTS:
            path = os.path.join(AUDIO_DIR, fn)
            vids.append({'filename': fn, 'size': os.path.getsize(path), 'mtime': os.path.getmtime(path), 'location': 'audio'})
    return jsonify({'videos': vids})
'''
@app.route('/upload', methods=['POST'])
def upload():
    """Upload a file into static/uploads (keeps original name but sanitized)."""
    f = request.files.get('file')
    if not f:
        return jsonify({'ok': False, 'error': 'no file'}), 400
    name = secure_filename(f.filename or f"upload_{datetime.utcnow().timestamp()}")
    ext = ext_of(name)
    if ext not in ALLOWED_VIDEO_EXTS:
        return jsonify({'ok': False, 'error': f'ext {ext} not allowed'}), 400
    outname = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}_{name}"
    dest = os.path.join(UPLOAD_DIR, outname)
    f.save(dest)
    ic('uploaded', dest)
    return jsonify({'ok': True, 'filename': outname})
'''
@app.route('/clip', methods=['POST'])
def clip():
    """
    Create a clip. JSON: { filename, start, end, video_only, location }
    location helps locate whether filename is in uploads, clips, or audio directories.
    """
    j = request.get_json() or {}
    filename = j.get('filename')
    start = float(j.get('start', 0))
    end = float(j.get('end', max(5, start + 5)))
    video_only = bool(j.get('video_only', True))
    location = j.get('location', 'uploads')

    if not filename:
        return jsonify({'ok': False, 'error': 'missing filename'}), 400

    # Determine source path using provided location
    if location == 'uploads':
        src = os.path.join(UPLOAD_DIR, filename)
    elif location == 'clips':
        src = os.path.join(CLIP_DIR, filename)
    elif location == 'audio':
        src = os.path.join(AUDIO_DIR, filename)
    else:
        src = os.path.join(UPLOAD_DIR, filename)

    if not os.path.exists(src):
        return jsonify({'ok': False, 'error': 'file not found: ' + src}), 404

    duration = max(0.05, end - start)
    outname = f"clip_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.mp4"
    outpath = os.path.join(CLIP_DIR, outname)

    # Use ffmpeg to cut precisely and re-encode to have consistent codec; remove audio if requested
    cmd = [
        'ffmpeg', '-y', '-ss', str(start), '-i', src, '-t', str(duration),
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23'
    ]
    if video_only:
        cmd += ['-an']
    else:
        cmd += ['-c:a', 'aac', '-b:a', '128k']
    cmd.append(outpath)

    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'out': outname})

@app.route('/export_video', methods=['POST'])
def export_video():
    """
    Export timeline (list of items) into a single joined MP4 (video-only).
    Timeline items should be {filename, location, start, end}
    """
    j = request.get_json() or {}
    timeline = j.get('timeline') or []
    if not timeline:
        return jsonify({'ok': False, 'error': 'empty timeline'}), 400

    parts = []
    tmp_created = []
    try:
        for item in timeline:
            fn = item['filename']
            loc = item.get('location', 'uploads')
            start = float(item.get('start', 0))
            end = float(item.get('end', start + 5))
            # resolve src
            if loc == 'uploads':
                src = os.path.join(UPLOAD_DIR, fn)
            elif loc == 'clips':
                src = os.path.join(CLIP_DIR, fn)
            elif loc == 'audio':
                src = os.path.join(AUDIO_DIR, fn)
            else:
                src = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(src):
                return jsonify({'ok': False, 'error': f'file {fn} not found in {loc}'}), 404
            tmp_name = f"tmp_{uuid.uuid4().hex[:8]}.mp4"
            tmp_path = os.path.join(CLIP_DIR, tmp_name)
            duration = max(0.05, float(end - start))

            # If item is audio, create a silent black video clip. Otherwise, process as video.
            if loc == 'audio':
                cmd = ['ffmpeg', '-y', '-f', 'lavfi', '-i', 'color=c=black:s=1280x720:r=30',
                       '-t', str(duration), '-c:v', 'libx264', '-preset', 'veryfast',
                       '-crf', '28', '-an', tmp_path]
            else:
                cmd = ['ffmpeg', '-y', '-ss', str(start), '-i', src, '-t', str(duration),
                       '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-an', tmp_path]

            rc, out = run_ffmpeg(cmd)
            if rc != 0:
                raise RuntimeError(out)
            parts.append(tmp_path)
            tmp_created.append(tmp_path)

        # create concat list file (must use absolute paths or safe 0)
        listfile = os.path.join(CLIP_DIR, f'concat_{uuid.uuid4().hex[:6]}.txt')
        with open(listfile, 'w') as f:
            for p in parts:
                # write absolute path (safer)
                f.write(f"file '{p.replace(chr(39), chr(92) + chr(39))}'\n")
        outname = f"joined_video_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.mp4"
        outpath = os.path.join(OUT_DIR, outname)
        cmd = ['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', listfile, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-an', outpath]
        rc, out = run_ffmpeg(cmd)
        if rc != 0:
            raise RuntimeError(out)
        return jsonify({'ok': True, 'output': outname})
    except Exception as e:
        ic('export error', e)
        return jsonify({'ok': False, 'error': str(e)}), 500
    finally:
        # cleanup tmp files and listfile
        try:
            for t in tmp_created:
                if os.path.exists(t): os.remove(t)
        except Exception:
            pass
        try:
            if 'listfile' in locals() and os.path.exists(listfile): os.remove(listfile)
        except Exception:
            pass

@app.route('/export_audio', methods=['POST'])
def export_audio():
    """
    Given timeline produce joined mp3 in static/output.
    Timeline items can be video files (extract audio) or audio files in static/audio.
    """
    j = request.get_json() or {}
    timeline = j.get('timeline') or []
    if not timeline:
        return jsonify({'ok': False, 'error': 'empty timeline'}), 400

    parts = []
    tmp_created = []
    try:
        for item in timeline:
            fn = item['filename']
            loc = item.get('location', 'uploads')
            start = float(item.get('start', 0))
            end = float(item.get('end', start + 5))
            # resolve src
            if loc == 'uploads':
                src = os.path.join(UPLOAD_DIR, fn)
            elif loc == 'clips':
                src = os.path.join(CLIP_DIR, fn)
            elif loc == 'audio':
                src = os.path.join(AUDIO_DIR, fn)
            else:
                src = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(src):
                return jsonify({'ok': False, 'error': f'file {fn} not found in {loc}'}), 404
            tmp_name = f"tmp_audio_{uuid.uuid4().hex[:8]}.mp3"
            tmp_path = os.path.join(AUDIO_DIR, tmp_name)
            duration = max(0.05, end - start)
            cmd = ['ffmpeg', '-y', '-ss', str(start), '-i', src, '-t', str(duration), '-vn', '-acodec', 'libmp3lame', '-q:a', '2', tmp_path]
            rc, out = run_ffmpeg(cmd)
            if rc != 0:
                raise RuntimeError(out)
            parts.append(tmp_path)
            tmp_created.append(tmp_path)

        # write list file for audio concat
        listfile = os.path.join(AUDIO_DIR, f'concat_audio_{uuid.uuid4().hex[:6]}.txt')
        with open(listfile, 'w') as f:
            for p in parts:
                f.write(f"file '{p.replace(chr(39), chr(92) + chr(39))}'\n")
        outname = f"joined_audio_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.mp3"
        outpath = os.path.join(OUT_DIR, outname)
        cmd = ['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', listfile, '-c:a', 'libmp3lame', '-q:a', '2', outpath]
        rc, out = run_ffmpeg(cmd)
        if rc != 0:
            raise RuntimeError(out)
        return jsonify({'ok': True, 'output': outname})
    except Exception as e:
        ic('audio export error', e)
        return jsonify({'ok': False, 'error': str(e)}), 500
    finally:
        try:
            for t in tmp_created:
                if os.path.exists(t): os.remove(t)
        except Exception:
            pass
        try:
            if 'listfile' in locals() and os.path.exists(listfile): os.remove(listfile)
        except Exception:
            pass

@app.route('/silence', methods=['POST'])
def silence():
    """Create an mp3 silence file of given duration (seconds) in static/audio."""
    j = request.get_json() or {}
    duration = float(j.get('duration', 1.0))
    if duration <= 0:
        return jsonify({'ok': False, 'error': 'duration must be > 0'}), 400
    outname = f"silence_{int(duration*1000)}ms_{uuid.uuid4().hex[:6]}.mp3"
    outpath = os.path.join(AUDIO_DIR, outname)
    # Create silence using anullsrc
    cmd = [
        'ffmpeg', '-y', '-f', 'lavfi', '-i', f"anullsrc=channel_layout=stereo:sample_rate=44100",
        '-t', str(duration), '-ac', '2', '-q:a', '9', outpath
    ]
    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'file': outname})

@app.route('/extract_audio', methods=['POST'])
def extract_audio():
    """
    Extract audio from a video file into an MP3.
    JSON: { filename, location }
    """
    j = request.get_json() or {}
    filename = j.get('filename')
    location = j.get('location', 'uploads')

    if not filename:
        return jsonify({'ok': False, 'error': 'missing filename'}), 400

    # Determine source path
    if location == 'uploads':
        src = os.path.join(UPLOAD_DIR, filename)
    elif location == 'clips':
        src = os.path.join(CLIP_DIR, filename)
    else:
        # Audio files don't have audio to extract, but let's prevent errors
        return jsonify({'ok': False, 'error': 'cannot extract audio from an audio file'}), 400

    if not os.path.exists(src):
        return jsonify({'ok': False, 'error': 'file not found: ' + src}), 404

    outname = f"audio_{os.path.splitext(filename)[0]}_{uuid.uuid4().hex[:6]}.mp3"
    outpath = os.path.join(AUDIO_DIR, outname)

    cmd = ['ffmpeg', '-y', '-i', src, '-vn', '-acodec', 'libmp3lame', '-q:a', '2', outpath]
    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'out': outname})

@app.route('/mux_audio', methods=['POST'])
def mux_audio():
    """
    Mux latest joined video and latest joined audio in static/output into a single MP4.
    This is a helper; you can also call export_video and export_audio then mux.
    """
    files = sorted(os.listdir(OUT_DIR), key=lambda x: os.path.getmtime(os.path.join(OUT_DIR, x)))
    last_video = None
    last_audio = None
    for fn in reversed(files):
        if ext_of(fn) in ALLOWED_VIDEO_EXTS and not last_video:
            last_video = fn
        if ext_of(fn) in ALLOWED_AUDIO_EXTS and not last_audio:
            last_audio = fn
        if last_video and last_audio:
            break
    if not last_video or not last_audio:
        return jsonify({'ok': False, 'error': 'need both a video and an audio file in static/output/'}), 400
    vpath = os.path.join(OUT_DIR, last_video)
    apath = os.path.join(OUT_DIR, last_audio)
    outname = f"muxed_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.mp4"
    outpath = os.path.join(OUT_DIR, outname)
    # copy video stream, encode audio to aac, map streams
    cmd = ['ffmpeg', '-y', '-i', vpath, '-i', apath, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-map', '0:v:0', '-map', '1:a:0', '-shortest', outpath]
    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'output': outname})

# ----------------------------
# Run server
# ----------------------------

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5100)