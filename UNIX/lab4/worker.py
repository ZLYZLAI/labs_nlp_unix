import os
import socket

import pika

QUEUE = "text_tasks"
WORKER = socket.gethostname()


def process_text(channel, method, properties, body):
    text = body.decode("utf-8")
    words = len(text.split())
    lines = len(text.splitlines())

    print(f"worker={WORKER} words={words} lines={lines}")
    channel.basic_ack(delivery_tag=method.delivery_tag)


def main():
    parameters = pika.URLParameters(os.environ["RABBITMQ_URL"])
    with pika.BlockingConnection(parameters) as connection:
        channel = connection.channel()
        channel.queue_declare(queue=QUEUE, durable=True)
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(queue=QUEUE, on_message_callback=process_text)
        print(f"worker={WORKER} ready")
        channel.start_consuming()


if __name__ == "__main__":
    main()
