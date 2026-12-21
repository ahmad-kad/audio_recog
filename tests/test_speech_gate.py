"""The array speech gate accepts the DOA speech flag as well as beam energy."""

from rover_voice.audio.direction import DirectionSample, DirectionTracker


def _sample(time, speech, energy):
    return DirectionSample(time=time, doa=90, speech=speech, free_beam=90, auto_beam=90, energy=energy)


def test_energy_alone_counts():
    tracker = DirectionTracker()
    tracker.add(_sample(10.0, False, 5.0))
    assert tracker.speech_seen_since(9.9)


def test_speech_flag_alone_counts():
    tracker = DirectionTracker()
    tracker.add(_sample(10.0, True, 0.0))
    assert tracker.speech_seen_since(9.9)


def test_neither_is_noise_and_old_samples_are_ignored():
    tracker = DirectionTracker()
    tracker.add(_sample(10.0, False, 0.0))
    tracker.add(_sample(5.0, True, 9.0))
    assert not tracker.speech_seen_since(9.9)
