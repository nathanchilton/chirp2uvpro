import os
import uuid
from flask import Blueprint, current_app, request, jsonify, render_template
from werkzeug.exceptions import HTTPException
from converter.logic import convert_format, ConversionError
from app.visitor import visitor_id
from database import get_db_connection

api_bp = Blueprint('api', __name__)

OUTPUT_FORMATS = ('chirp', 'btech', 'clipboard')
INPUT_FORMATS = ('auto',) + OUTPUT_FORMATS

# Use absolute path or relative to app root for consistency
UPLOAD_FOLDER = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'uploads'))
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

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
    """Converts using the formats named in a request. Returns (output, warning)."""
    input_format = form.get('input_format', 'auto')
    output_format = form.get('output_format', 'btech')
    if input_format not in INPUT_FORMATS:
        raise ConversionError('Unsupported input format')
    if output_format not in OUTPUT_FORMATS:
        raise ConversionError('Unsupported output format')
    return convert_format(content, input_format, output_format)

@api_bp.route('/convert/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return alert('No file part', 400)
    file = request.files['file']
    if file.filename == '':
        return alert('No selected file', 400)
    
    try:
        filename = str(uuid.uuid4()) + "_" + file.filename
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        file.save(file_path)
        
        # Read content for conversion
        with open(file_path, 'r') as f:
            csv_content = f.read()
        
        output_csv, warning = convert_request(csv_content, request.form)
        
        if not output_csv:
            return alert('Conversion produced no content', 200, 'info')
        
        # Create output filename
        output_filename = f"converted_{uuid.uuid4()}.csv"
        output_path = os.path.join(UPLOAD_FOLDER, output_filename)
        
        with open(output_path, 'w') as f:
            f.write(output_csv)
            
        record_conversion(file.filename, output_filename, warning)
        
        return render_template(
            'partials/result.html',
            message='File uploaded and converted successfully!',
            output=output_csv,
            output_filename=output_filename,
            warning=warning,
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
        
        output_csv, warning = convert_request(content, data)
        
        if not output_csv:
            return alert('Conversion produced no content', 200, 'info')

        record_conversion('pasted_content', 'pasted_content', warning)
        
        return render_template(
            'partials/result.html',
            message='Content pasted and converted successfully!',
            output=output_csv,
            warning=warning,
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
