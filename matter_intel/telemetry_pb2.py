# Generated bindings for the supplied telemetry.proto. Do not edit.
from google.protobuf import descriptor_pool as _descriptor_pool
from google.protobuf.internal import builder as _builder
from google.protobuf import timestamp_pb2 as google_dot_protobuf_dot_timestamp__pb2

DESCRIPTOR = _descriptor_pool.Default().AddSerializedFile(b'\n\x0ftelemetry.proto\x12\x0ctelemetry.v1\x1a\x1fgoogle/protobuf/timestamp.proto"\x8d\x01\n\x0eTelemetryPoint\x12-\n\ttimestamp\x18\x01 \x01(\x0b2\x1a.google.protobuf.Timestamp\x12\x10\n\x08latitude\x18\x02 \x01(\x01\x12\x11\n\tlongitude\x18\x03 \x01(\x01\x12\x10\n\x08altitude\x18\x04 \x01(\x01\x12\x15\n\rtemperature_1\x18\x05 \x01(\x01">\n\x0eTelemetryBatch\x12,\n\x06points\x18\x01 \x03(\x0b2\x1c.telemetry.v1.TelemetryPointb\x06proto3')
_builder.BuildMessageAndEnumDescriptors(DESCRIPTOR, globals())
_builder.BuildTopDescriptorsAndMessages(DESCRIPTOR, 'telemetry_pb2', globals())
