from core.subtitle_parser import Subtitle


class HistoryManager:
    """Snapshots contain immutable values, never live Qt/model objects."""
    def __init__(self, max_stack=100):
        self.max_stack = max_stack
        self.clear()

    def clear(self):
        self.undo_stack = []
        self.redo_stack = []
        self.current_snapshot = self.saved_snapshot = ()
        self.changed_rows = None

    def set_initial_state(self, subtitles):
        self.clear()
        self.current_snapshot = self._snapshot(subtitles)
        self.mark_saved()

    def mark_saved(self):
        self.saved_snapshot = self.current_snapshot

    @property
    def dirty(self):
        return self.current_snapshot != self.saved_snapshot

    def _snapshot(self, rows):
        previous = self.current_snapshot
        result = []
        for i, sub in enumerate(rows):
            values = (sub.index, sub.start_time, sub.end_time, sub.text)
            # Share unchanged entries across snapshots instead of deep-copying every object.
            result.append(previous[i] if i < len(previous) and previous[i] == values else values)
        return tuple(result)

    def commit(self, subtitles):
        snapshot = self._snapshot(subtitles)
        if snapshot == self.current_snapshot:
            return False
        self.undo_stack.append(self.current_snapshot)
        if len(self.undo_stack) > self.max_stack:
            self.undo_stack.pop(0)
        self.current_snapshot = snapshot
        self.redo_stack.clear()
        return True

    def _restore(self, source, destination, live):
        if not source:
            return None
        destination.append(self.current_snapshot)
        self.current_snapshot = snapshot = source.pop()
        # Keep model identity and avoid rebuilding the scene for text-only changes.
        if live is not None and len(snapshot) == len(live) and all(
                (s.index, s.start_time, s.end_time) == row[:3] for s, row in zip(live, snapshot)):
            self.changed_rows = []
            for i, (sub, row) in enumerate(zip(live, snapshot)):
                if sub.text != row[3]:
                    sub.text = row[3]
                    self.changed_rows.append(i)
            return live
        self.changed_rows = None
        return [Subtitle(*values) for values in snapshot]

    def undo(self, current_live_subtitles):
        return self._restore(self.undo_stack, self.redo_stack, current_live_subtitles)

    def redo(self, current_live_subtitles=None):
        return self._restore(self.redo_stack, self.undo_stack, current_live_subtitles)
