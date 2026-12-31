# Radio Frequency Configuration Converter

A web application and CLI tool built with Python, HTMX, and a modern CSS framework to convert CSV files between CHIRP, BTECH UV-Pro, and Clipboard formats.

## 🚀 Overview

This application provides a bi-directional conversion tool for radio channel lists, allowing users to convert between the CHIRP format (from [chirpmyradio.com](https://chirpmyradio.com)) and the format used by the BTECH UV-Pro.

## ✨ Features

*   **Flexible Conversion:** Convert between CHIRP, BTECH UV-Pro, and Clipboard formats.
*   **Auto-detection:** Automatically detect the input format when "Auto-detect" is selected.
*   **Bi-directional:** Convert from any of the three formats to any other.
*   **File Handling:** Ability to upload/download CSV files.
*   **Preview:** Shows the converted channels, flags the ones that need checking, and lets you choose which ones to include.
*   **Private History:** Conversion history and downloads are only available to the browser that made them. Uploaded files are not stored. Converted files and history are deleted after 7 days.
*   **Channel Limiting:** The BTECH UV-Pro holds 30 channels per group, so the web page splits a longer list into one file per group. The command line converts only the first 30, with a warning.
*   **Interactive Input:** Features a text area for copying/pasting CSV content.
*   **User Interface:** Built with HTMX for dynamic interactivity and styled with a modern CSS framework.
*   **Testing:** Includes a comprehensive suite of unit tests to ensure correct and prevent regressions.
*   **End-to-End Testing:** Includes Playwright tests for verifying the full user flow.

## 🛠️ Technology Stack

*   **Backend:** Python (Flask)
*   **Frontend:** HTMX
*   **Styling:** Modern CSS Framework (Water.css)
*   **Database:** SQLite
*   **Testing:** Pytest, Playwright

## ⚙️ Installation & Setup

1.  **Clone the repository:**
    ```bash
    git clone <repository-url>
    cd chirp2uvpro
    ```

2.  **Create and activate a virtual environment:**
    ```bash
    python -m venv venv
    source venv/bin/activate  # On macOS/Linux
    # venv\Scripts\activate  # On Windows
    ```

3.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Run the application:**
    ```bash
    python src/app/main.py
    ```
    The application will be available at `http://localhost:5000`.

## 🐳 Docker Deployment

You can run the application using Docker and Docker Compose. This setup includes the application itself and a Cloudflare Tunnel for secure remote access.

1.  **Create a `.env` file** in the root directory with your Cloudflare Tunnel token:
    ```env
    CLOUDFLARE_TUNNEL_TOKEN=your_token_here
    ```

2.  **Build and run the containers:**
    ```bash
    # If you encounter issues with stale containers, run: docker-compose down
    # If you are not in the docker group, you may need to use sudo
    sudo docker-compose up --build -d
    ```

**Note:** If you have recently added your user to the `docker` group, you will need to log out and back in (or start a new session) for the changes to take effect. You can use `sudo` as a temporary workaround.

Once started, the application is accessible at `http://localhost:5000` on the same computer, and via the public URL configured in your Cloudflare Dashboard (pointing to `http://localhost:5000`).

**Note:** The Cloudflare Tunnel service is configured with `network_mode: "host"` to allow it to reach the Flask application running on the host's port 5000.

To allow other computers on your network to connect directly, change the port mapping in `docker-compose.yml` from `"127.0.0.1:5000:5000"` to `"5000:5000"`. The application has no login, so anyone who can reach it can use it.

The database, converted files and secret key are kept in the `converter-data` volume, so they survive rebuilding the container.

## 🔧 Configuration

These environment variables are optional. For Docker, add them under `environment:` for the `chirp-converter` service in `docker-compose.yml`.

| Variable | Default | Description |
| --- | --- | --- |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Address to listen on. Use `0.0.0.0` to allow connections from other computers. |
| `DATA_DIR` | not set (`/data` in Docker) | Folder for the database, converted files (in `uploads/`) and secret key. If not set, they are kept in `src/database/` and `src/app/uploads/`. |
| `RETENTION_DAYS` | `7` | Converted files and history older than this are deleted at the next conversion. |
| `SECRET_KEY` | random | Signs the cookie that ties history to a browser. If not set, a key is created and kept next to the database. Changing it hides existing history. |

Uploads and pasted text are limited to 2 MB.

## 📚 Usage

1.  **Upload/Paste:** Upload a CSV file or paste content into the "Text Input" tab.
2.  **Configure Formats:** Select the input format (or Auto-detect) and the desired output format.
3.  **Convert:** Initiate the conversion process.
4.  **Check the Preview:** Read any warnings, and check the flagged channels. To leave some out, untick them and press "Convert selected channels".
5.  **View Results:** Download the converted file or copy the result from the text area.
6.  **History:** Review your past conversions on the page.

**Before transmitting, check the frequencies and tones on the radio.** Files made by versions before the fix for [issue #5](https://github.com/nathanchilton/chirp2uvpro/issues/5) have transmit and receive swapped on repeater channels: convert the original files again.

The formats are described in [docs/chirp_format.md](docs/chirp_format.md), [docs/btech_format.md](docs/btech_format.md) and [docs/clipboard_format.md](docs/clipboard_format.md). For the UV-Pro, see also the official guide: [https://baofengtech.com/your-complete-channel-import-guide-for-gmrs-pro-uv-pro/](https://baofengtech.com/your-complete-channel-import-guide-for-gmrs-pro-uv-pro/)

## 💻 Command Line Interface (CLI)

For automation and headless environments, use the built-in CLI tool.

### Installation

Ensure you have the project dependencies installed:

```bash
pip install -r requirements.txt
```

### Usage

The CLI tool allows you to convert between formats directly from your terminal.

```bash
python src/cli/main.py convert --from <format> --to <format> [options]
```

#### Arguments:

*   `--from <format>`: The source format (`chirp`, `btech`, or `clipboard`). **Required.**
*   `--to <format>`: The target format (`chirp`, `btech`, or `clipboard`). **Required.**
*   `--input <file>`: Path to the input file (defaults to `stdin`).
*   `--output <file>`: Path to the output file (defaults to `stdout`).
*   `--clipboard-format <format>`: (Only for clipboard output) The format for clipboard output (`json` or `csv`). Defaults to `json`.

The CLI reads UTF-8 (with or without a BOM) and falls back to Windows-1252,
just like the web app. It writes UTF-8. If conversion fails or finds no
channels, the command exits with an error and leaves `--output` untouched.

#### Examples:

**Convert CHIRP to BTECH:**

```bash
python src/cli/main.py convert --from chirp --to btech --input input.csv --output output.csv
```

**Convert BTECH to Clipboard (JSON):**

```bash
python src/cli/main.py convert --from btech --to clipboard --input btech.csv --clipboard-format json
```

**Using stdin/stdout:**

```bash
cat input.csv | python src/cli/main.py convert --from chirp --to btech
```

## 🧪 Running Tests

Install the test dependencies first:
```bash
pip install -r requirements-dev.txt
playwright install chromium
```

### Unit Tests
Run the unit tests using pytest:
```bash
source venv/bin/activate
pytest tests/unit
```

### End-to-End (E2E) Tests
Run the Playwright-based E2E tests:
```bash
source venv/bin/activate
pytest tests/e2e
```

## 📂 Project Structure

*   `src/app/`: Main application logic and routes.
*   `src/app/templates/`: HTML templates and partials.
*   `src/database/`: Database connection and management.
*   `src/converter/`: Core conversion logic.
*   `tests/`: Test suites (Unit and E2E).
*   `docs/`: Descriptions of the file formats.

## 🛡️ License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
