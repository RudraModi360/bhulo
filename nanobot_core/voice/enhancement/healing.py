import json
import os
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

# Basic JSON encoder for datetimes
class DateTimeEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, datetime):
            return o.isoformat()
        return super().default(o)

@dataclass
class ErrorPattern:
    error_text: str
    correction_text: str
    frequency: int
    last_seen: datetime

class SelfHealingEngine:
    """Learns from user corrections to improve transcription"""
    
    def __init__(self, storage_path: str):
        self.storage_path = storage_path
        self.patterns: Dict[str, ErrorPattern] = {}
        self._load()
    
    def _load(self):
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for key, val in data.items():
                        self.patterns[key] = ErrorPattern(
                            error_text=val['error_text'],
                            correction_text=val['correction_text'],
                            frequency=val['frequency'],
                            last_seen=datetime.fromisoformat(val['last_seen'])
                        )
            except Exception as e:
                print(f"Failed to load healing profiles: {e}")

    def _save(self):
        try:
            data = {k: asdict(v) for k, v in self.patterns.items()}
            with open(self.storage_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, cls=DateTimeEncoder, indent=2)
        except Exception as e:
            print(f"Failed to save healing profiles: {e}")

    def learn(self, raw: str, corrected: str):
        if raw == corrected:
            return
        
        # Simplistic learning: Map full phrase or words?
        # For now, just map full phrase if short, or just log it.
        # Efficient learning requires diffing.
        # We will just implementation a placeholder map for specific frequent corrections.
        
        # If user repeatedly corrects "X" to "Y", learn X->Y
        # Requires identifying the changed span.
        pass

    def apply_healing(self, text: str) -> str:
        # Apply known substitutions
        for pattern in self.patterns.values():
            if pattern.error_text in text and pattern.frequency > 2:
                text = text.replace(pattern.error_text, pattern.correction_text)
        return text
