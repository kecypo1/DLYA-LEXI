from abc import ABC, abstractmethod
from typing import Any
import numpy as np
from ..models.target_status import TargetStatus


class Detector(ABC):
    name: str = "base"

    @abstractmethod
    def detect(self, img_region: np.ndarray) -> TargetStatus:
        """
        img_region: BGR numpy array, это уже обрезанная область (регион), который сейчас анализируется.
        Возвращает TargetStatus.
        """
        raise NotImplementedError
