# step 1: TypeScript
FROM node:22-slim AS ts
WORKDIR /src
COPY static/app.ts .
RUN npx -y -p typescript@5 tsc --target es2022 --lib es2022,dom,dom.iterable --strict app.ts

# step 2: Python
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=ts /src/app.js static/app.js
CMD ["python", "app.py"]
