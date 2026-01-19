import copy

class HistoryManager:
    def __init__(self, max_stack=100):
        self.undo_stack = []
        self.redo_stack = []
        self.max_stack = max_stack
        self.current_snapshot = [] # The "Last Known Good" state

    def set_initial_state(self, subtitles):
        """
        Call this when loading a new file.
        """
        self.current_snapshot = copy.deepcopy(subtitles)
        self.undo_stack.clear()
        self.redo_stack.clear()

    def clear(self):
        """
        Completely reset the history state.
        """
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.current_snapshot = []

    def commit(self, new_subtitles):
        """
        Call this AFTER a change is finished (e.g. mouse release).
        """
        if self._states_equal(new_subtitles, self.current_snapshot):
            return  # No-op if nothing changed
        # Push the PREVIOUS state to undo stack
        self.undo_stack.append(self.current_snapshot)
        
        # Update current snapshot to the NEW state
        self.current_snapshot = copy.deepcopy(new_subtitles)
        
        # Clear redo because we branched off
        self.redo_stack.clear()
        
        # Limit stack size
        if len(self.undo_stack) > self.max_stack:
            self.undo_stack.pop(0)
            
        print(f"History: Commit. Undo steps: {len(self.undo_stack)}")

    def undo(self, current_live_subtitles):
        """
        Returns the state to restore to, or None if empty.
        """
        if not self.undo_stack:
            return None
            
        # Push CURRENT live state to Redo
        # (We use current_live_subtitles because the user might have made uncommitted changes,
        # or simply because it represents the state we are leaving)
        # Actually, self.current_snapshot SHOULD match current_live_subtitles if we commit properly.
        # But to be safe, let's snapshot the 'state being undone'.
        
        self.redo_stack.append(self.current_snapshot)
        
        # Pop previous state
        prev_state = self.undo_stack.pop()
        self.current_snapshot = prev_state
        
        print(f"History: Undo. Remaining: {len(self.undo_stack)}")
        return copy.deepcopy(prev_state) # Return a copy so UI doesn't mutate history directly

    def redo(self):
        """
        Returns the state to restore to.
        """
        if not self.redo_stack:
            return None
            
        # Push CURRENT snapshot to Undo
        self.undo_stack.append(self.current_snapshot)
        
        # Pop future state
        next_state = self.redo_stack.pop()
        self.current_snapshot = next_state
        
        print(f"History: Redo. Remaining: {len(self.redo_stack)}")
        return copy.deepcopy(next_state)

    @staticmethod
    def _states_equal(a, b):
        if len(a) != len(b):
            return False
        for sa, sb in zip(a, b):
            if (
                sa.start_time != sb.start_time or
                sa.end_time != sb.end_time or
                sa.text != sb.text
            ):
                return False
        return True
