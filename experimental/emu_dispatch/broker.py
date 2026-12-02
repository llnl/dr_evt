"""RabbitMQ transport for the disposable, single-user experiment vhost."""

import json
import os
import time
import uuid

import pika


EXCHANGES = {
    "msched.cmd": "direct", "msched.broadcast": "fanout",
    "msched.presence": "topic", "msched.status": "topic",
    "msched.events": "topic", "msched.reply": "direct",
    "msched.api": "direct",  # Test API; production northbound gRPC is not implemented.
}


class Broker:
    """Own one blocking AMQP connection, used only from its process event loop."""

    def __init__(self):
        parameters = pika.URLParameters(os.environ["EMU_AMQP_URL"])
        self.owner = parameters.credentials.username
        self.connection = pika.BlockingConnection(parameters)
        self.channel = self.connection.channel()
        for exchange, kind in EXCHANGES.items():
            self.channel.exchange_declare(exchange, kind, durable=True)
        self.channel.confirm_delivery()
        self.channel.basic_qos(prefetch_count=1)

    def queue(self, name, bindings, durable=True):
        self.channel.queue_declare(name, durable=durable, auto_delete=not durable)
        for exchange, routing_key in bindings:
            self.channel.queue_bind(name, exchange, routing_key)

    def publish(self, exchange, key, kind, body, iid="", correlation_id=None, reply_to=None):
        message = {"v": 1, "type": kind, "iid": iid, "ts": time.time(), "body": body}
        self.channel.basic_publish(
            exchange, key, json.dumps(message).encode(), mandatory=True,
            properties=pika.BasicProperties(
                content_type="application/json", delivery_mode=2,
                message_id=str(uuid.uuid4()), user_id=self.owner,
                correlation_id=correlation_id, reply_to=reply_to,
            ),
        )

    def poll(self, queue):
        method, properties, payload = self.channel.basic_get(queue, auto_ack=False)
        if method is None:
            self.connection.process_data_events(time_limit=0.02)
            return None
        try:
            message = json.loads(payload)
            if message["v"] != 1 or properties.user_id != self.owner:
                raise ValueError("unsupported version or unauthenticated test-vhost identity")
            return method.delivery_tag, properties, message
        except (ValueError, KeyError, TypeError):
            self.channel.basic_reject(method.delivery_tag, requeue=False)
            raise

    def ack(self, tag):
        self.channel.basic_ack(tag)

    def close(self):
        if self.connection.is_open:
            self.connection.close()
