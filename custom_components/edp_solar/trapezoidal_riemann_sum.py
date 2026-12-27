import logging

_LOGGER = logging.getLogger(__name__)

class TrapezoidalRiemannSum:
    def __init__(self):
        self.last_timestamp = None
        self.last_value = None
        self.sum = 0.0

    def add_point(self, timestamp, value, max_interval=None):
        """
        Feed a new point (timestamp, value) to the Riemann sum calculator.
        The first point initializes the state; area is only calculated from the second point onward.
        If max_interval is provided and (timestamp - last_timestamp) exceeds it,
        no area is integrated over the gap (preventing phantom energy accumulation
        during extended offline periods).
        Returns the current sum.
        """
        if self.last_timestamp is not None and self.last_value is not None:
            delta_t = timestamp - self.last_timestamp
            if delta_t > 0:
                if max_interval is None or delta_t <= max_interval:
                    area = 0.5 * (self.last_value + value) * delta_t
                    self.sum += area
                else:
                    _LOGGER.debug(
                        "Riemann sum: delta_t (%.1fs) exceeded max_interval (%ss). Gap not integrated.",
                        delta_t,
                        max_interval,
                    )
        # Update last point for next call
        self.last_timestamp = timestamp
        self.last_value = value
        return self.sum

    def get_sum(self):
        """
        Return the current Riemann sum.
        """
        return self.sum

    def set_initial_sum(self, initial_sum: float):
        """
        Set the initial accumulated Riemann sum (used for state restoration on restart).
        Only updates if current sum is 0.0 to prevent overwriting active accumulation.
        """
        if self.sum == 0.0 and initial_sum is not None:
            self.sum = float(initial_sum)

    def reset(self):
        """
        Reset the Riemann sum calculator to its initial state.
        """
        self.last_timestamp = None
        self.last_value = None
        self.sum = 0.0

    def get_last_point(self):
        """
        Return the last timestamp and value as a tuple.
        """
        return (self.last_timestamp, self.last_value)
