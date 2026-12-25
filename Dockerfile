# Use an official Python runtime as a parent image
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

# Set the working directory in the container
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Create a virtual environment
RUN python -m venv $VIRTUAL_ENV

# Copy the requirements file into the container
COPY requirements.txt .

# Install the Python dependencies into the virtual environment
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code into the container
COPY . .

# Run as an ordinary user that can only write to /data (database, converted files, secret key)
RUN useradd --system --uid 10001 appuser && install -d -o appuser /data
ENV DATA_DIR=/data
VOLUME /data
USER appuser

# Listen on all of the container's interfaces. docker-compose.yml limits who can reach it.
ENV HOST=0.0.0.0

# Expose the port the app runs on
EXPOSE 5000

# Set PYTHONPATH to include /app/src so that imports work correctly
ENV PYTHONPATH="/app/src"

# Command to run the application
CMD ["python", "src/app/main.py"]

