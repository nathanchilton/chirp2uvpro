import contextlib
import os
import re
import time
import uuid
from flask import Blueprint, current_app, request, jsonify, render_template
from werkzeug.exceptions import HTTPException
from converter.logic import convert, ConversionError
from converter.preview import preview_rows
from app.visitor import visitor_id
from database import DATA_DIR, get_db_connection

api_bp = Blueprint('api', __name__)

OUTPUT_FORMATS = ('chirp', 'btech', 'clipboard')
INPUT_FORMATS = ('auto',) + OUTPUT_FORMATS

# Holds converted files. What visitors upload is never written to disk.
UPLOAD_FOLDER = os.path.join(DATA_DIR or os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'uploads')
RETENTION_DAYS = float(os.environ.get('RETENTION_DAYS', 7))
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# "converted_<uuid>.csv", and "<uuid>_<name>" for the uploads that older versions kept
STORED_NAME = re.compile(r'(converted_)?[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}[._]')

def delete_expired():
    """Deletes converted files and history older than RETENTION_DAYS."""
    cutoff = time.time() - RETENTION_DAYS * 86400
    for name in os.listdir(UPLOAD_FOLDER):
        path = os.path.join(UPLOAD_FOLDER, name)
        # Another request may delete the same file first
        with contextlib.suppress(FileNotFoundError):
            if STORED_NAME.match(name) and os.path.getmtime(path) < cutoff:
                os.remove(path)
    conn = get_db_connection()
    with conn:
        conn.execute("DELETE FROM conversion_history WHERE timestamp < datetime(?, 'unixepoch')", (cutoff,))
    conn.close()

def decode_upload(data):
    """CHIRP and the UV-Pro app write UTF-8. Spreadsheets may save as Windows-1252 instead."""
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1252', errors='replace')

def record_conversion(input_filename, output_filename, warning):
    conn = get_db_connection()
    with conn:
        conn.execute(
            'INSERT INTO conversion_history (input_filename, output_filename, status, warning, session_id) VALUES (?, ?, ?, ?, ?)',
            (input_filename, output_filename, 'success', warning, visitor_id())
        )
    conn.close()

@api_bp.route('/health', methods=['GET'])
def health_check():
    return 'OK', 200

def alert(message, status, level='danger'):
    return render_template('partials/alert.html', message=message, level=level), status

def convert_request(content, form):
    """Converts using the formats named in a request. Returns (output, warning, preview rows)."""
    input_format = form.get('input_format', 'auto')
    output_format = form.get('output_format', 'btech')
    if input_format not in INPUT_FORMATS:
        raise ConversionError('Unsupported input format')
    if output_format not in OUTPUT_FORMATS:
        raise ConversionError('Unsupported output format')
    result = convert(content, input_format, output_format)
    return result.output, result.warning, preview_rows(result.channels, output_format)

@api_bp.route('/convert/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return alert('No file part', 400)
    file = request.files['file']
    if file.filename == '':
        return alert('No selected file', 400)
    
    try:
        output_csv, warning, rows = convert_request(decode_upload(file.read()), request.form)
        
        if not output_csv:
            return alert('Conversion produced no content', 200, 'info')
        
        # Before saving, so that a RETENTION_DAYS of 0 doesn't delete the new file
        delete_expired()

        # Create output filename
        output_filename = f"converted_{uuid.uuid4()}.csv"
        output_path = os.path.join(UPLOAD_FOLDER, output_filename)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(output_csv)
            
        record_conversion(file.filename, output_filename, warning)
        
        return render_template(
            'partials/result.html',
            message='File uploaded and converted successfully!',
            output=output_csv,
            output_filename=output_filename,
            warning=warning,
            rows=rows,
        )
        
    except ConversionError as e:
        return alert(f'Conversion Error: {e}', 400)
    except Exception:
        current_app.logger.exception('Upload conversion failed')
        return alert('Something went wrong while converting the file.', 500)

@api_bp.route('/convert/paste', methods=['POST'])
def paste_conversion():
    try:
        data = request.get_json() if request.is_json else request.form
        content = data.get('content', '')

        if not content:
            return alert('No content provided', 400)
        
        output_csv, warning, rows = convert_request(content, data)
        
        if not output_csv:
            return alert('Conversion produced no content', 200, 'info')

        delete_expired()
        record_conversion('pasted_content', 'pasted_content', warning)
        
        return render_template(
            'partials/result.html',
            message='Content pasted and converted successfully!',
            output=output_csv,
            warning=warning,
            rows=rows,
        )

    except ConversionError as e:
        return alert(f'Conversion Error: {e}', 400)
    except HTTPException:
        raise
    except Exception:
        current_app.logger.exception('Paste conversion failed')
        return alert('Something went wrong while converting the content.', 500)


@api_bp.route('/location', methods=['POST'])
def set_location():
    data = request.get_json()
    if not data or 'latitude' not in data or 'longitude' not in data:
        return jsonify({"error": "Missing latitude or longitude"}), 400
    
    lat = data.get('latitude')
    lon = data.get('longitude')
    
    # For now, we just log it and return success. 
    # In a real app, we might store this in the session or database.
    print(f"Received location: Lat {lat}, Lon {lon}")
    
    return jsonify({"status": "success", "message": f"Location updated: {lat}, {lon}"}), 200

@api_bp.route('/history/fragment', methods=['GET'])
def history_fragment():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT input_filename, output_filename, status, warning, datetime(timestamp, \'localtime\') as timestamp FROM conversion_history WHERE session_id = ? ORDER BY timestamp DESC, id DESC', (visitor_id(),))
    rows = cur.fetchall()
    conn.close()
    
    return render_template('partials/history_fragment.html', history_items=rows)
