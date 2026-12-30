FROM public.ecr.aws/docker/library/python:3.13-slim
WORKDIR /app
COPY requirements.txt .
COPY wheels /wheels
RUN pip install --no-index --find-links=/wheels -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY *.py ./
COPY backend ./backend
COPY custom ./custom
COPY web ./web
USER 10001
ENV DATA_DIR=/data PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--port","8000","--no-proxy-headers"]
