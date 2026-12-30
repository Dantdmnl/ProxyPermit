"""Moments that return every day or every week, in the local time of the server."""
from datetime import datetime, timedelta


def planned(settings, now):
    """The last moment on or before now that was planned, and the next one."""
    moment = datetime.fromtimestamp(now)
    last = moment.replace(hour=settings['hour'], minute=0, second=0, microsecond=0, fold=0)  # An hour that returns in autumn counts once.
    step = 1
    if settings['every'] == 'week':
        step, last = 7, last - timedelta(days=(moment.weekday() - settings['weekday']) % 7)
    if last > moment:
        last -= timedelta(days=step)
    return last.timestamp(), (last + timedelta(days=step)).timestamp()
