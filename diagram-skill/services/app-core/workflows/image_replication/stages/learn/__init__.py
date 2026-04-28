"""Learn stages __init__: auto-import all stage modules."""

from workflows.image_replication.stages.learn.ingress import IngressStage  # noqa: F401
from workflows.image_replication.stages.learn.shape_detection import ShapeDetectionStage  # noqa: F401
from workflows.image_replication.stages.learn.shape_style import ShapeStyleStage  # noqa: F401
from workflows.image_replication.stages.learn.text_recognition import TextRecognitionStage  # noqa: F401
