# Dashboard image. NOT built or tested in the development session (no Docker daemon there).
# It serves the committed synthetic sample only; the real data is private and never copied in.
FROM python:3.12-slim
WORKDIR /srv
COPY pyproject.toml requirements.txt README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[app]"
COPY app ./app
COPY sample/gold ./sample/gold
COPY eval ./eval
COPY .streamlit ./.streamlit
ENV PYTHONUNBUFFERED=1
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8501/_stcore/health')"
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
