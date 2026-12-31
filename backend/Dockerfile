FROM public.ecr.aws/lambda/python:3.12

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt --target "${LAMBDA_TASK_ROOT}"

COPY app/ ./app/
CMD ["app.main.handler"]
