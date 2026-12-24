FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core/ ./core/
COPY booking/ ./booking/
COPY frontend/ ./frontend/
RUN useradd --create-home rush && mkdir /data && chown rush /data
USER rush
ENV BOOKING_DB=/data/booking.db
EXPOSE 8008
CMD ["python","-m","uvicorn","core.main:app","--host","0.0.0.0","--port","8008"]
