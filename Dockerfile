# Only for trying the page and the API: in a container the assistant sees the container, not your computer.
FROM node:24-alpine AS page
WORKDIR /page
COPY frontend/package*.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home app && mkdir data && chown app data
COPY . .
COPY --from=page /page/dist frontend/dist
USER app
ENV PC_ASSISTANT_HOST=0.0.0.0 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "main.py", "--web"]
