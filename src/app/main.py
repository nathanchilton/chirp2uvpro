import sys
import os
import traceback
import logging
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, abort, render_template, request, send_from_directory
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException
from converter.logic import chirp_to_btech, btech_to_chirp, ConversionError
from app.api.routes import api_bp, UPLOAD_FOLDER
from app.visitor import load_secret_key, visitor_id
from database import get_db_connection, init_db

# Configure logging
logging.basicConfig(level=logging.DEBUG, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 2 * 1024 * 1024

app = Flask(__name__, 
            static_folder='static', 
            template_folder='templates')
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_SAMESITE='Lax',
    # The token lasts as long as the session, so a page left open keeps working
    WTF_CSRF_TIME_LIMIT=None,
    # The biggest sample file, with 197 channels, is about 15 KB
    MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
    MAX_FORM_MEMORY_SIZE=MAX_UPLOAD_BYTES,
)
CSRFProtect(app)
app.register_blueprint(api_bp, url_prefix='/api')
init_db()

@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    message = 'This page has expired. Reload it and try again.'
    return render_template('partials/alert.html', message=message, level='danger'), 400

@app.errorhandler(413)
def handle_too_large(e):
    message = f'That is too large. The limit is {MAX_UPLOAD_BYTES // 1024 // 1024} MB.'
    return render_template('partials/alert.html', message=message, level='danger'), 413

@app.errorhandler(Exception)
def handle_exception(e):
    """Logs the error and returns a 500 error."""
    if isinstance(e, HTTPException):
        return e

    app.logger.error("An unhandled exception occurred:")
    app.logger.error(traceback.format_exc())
    return {"error": "Internal Server Error"}, 500

@app.route('/health')
def health_check():
    return {"status": "healthy"}, 200


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/converter-ui')
def converter_ui():
    mode = request.args.get('mode', 'chirp_to_btech')
    return render_template('partials/converter_ui.html', mode=mode)

@app.route('/converter-file-ui', methods=['GET'])
def converter_file_ui():
    return render_template('partials/converter_file_ui.html')

@app.route('/converter-text-ui', methods=['GET'])
def converter_text_ui():
    return render_template('partials/converter_text_ui.html')

@app.route('/downloads/<filename>')
def download_file(filename):
    """Serves a converted file, but only to the visitor who made it."""
    conn = get_db_connection()
    row = conn.execute(
        'SELECT 1 FROM conversion_history WHERE output_filename = ? AND session_id = ?',
        (filename, visitor_id())
    ).fetchone()
    conn.close()
    if row is None:
        abort(404)
    return send_from_directory(UPLOAD_FOLDER, filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=False, host=os.environ.get('HOST', '127.0.0.1'), port=5000)

