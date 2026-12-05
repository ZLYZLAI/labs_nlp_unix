import os

import pika
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

QUEUE = "text_tasks"
app = FastAPI()


class TextRequest(BaseModel):
    text: str


@app.post("/analyze", status_code=202)
def analyze(request: TextRequest):
    parameters = pika.URLParameters(os.environ["RABBITMQ_URL"])
    try:
        with pika.BlockingConnection(parameters) as connection:
            channel = connection.channel()
            channel.queue_declare(queue=QUEUE, durable=True)
            channel.confirm_delivery()
            channel.basic_publish(
                exchange="",
                routing_key=QUEUE,
                body=request.text.encode("utf-8"),
                properties=pika.BasicProperties(delivery_mode=2),
                mandatory=True,
            )
    except pika.exceptions.AMQPError as error:
        raise HTTPException(status_code=503, detail="RabbitMQ is unavailable") from error

    return {"status": "queued"}
