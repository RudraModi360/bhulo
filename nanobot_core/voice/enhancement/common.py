from dataclasses import dataclass, field
from typing import List, Dict, Optional
from datetime import datetime

@dataclass
class AudioFeatures:
    """Extracted audio features"""
    energy: float
    zero_crossings: int
    pitch: float
    duration_ms: float
    snr: float  # Signal-to-noise ratio
    silence_ratio: float

@dataclass
class FillerSpan:
    """Represents a detected filler word"""
    start: int
    end: int
    text: str
    filler_type: str  # "um", "uh", "like", etc.
    confidence: float
    correction: str = ""

@dataclass
class RepetitionSpan:
    """Represents a detected repetition or self-correction"""
    start: int
    end: int
    text: str
    repetition_type: str  # "word_repeat", "phrase_repeat", "self_correction"
    correction: str

@dataclass
class NBestHypothesis:
    """Represents a single transcription hypothesis"""
    text: str
    confidence: float
    tokens: List[int]
    log_probability: float
    word_timestamps: List[Dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "confidence": self.confidence,
            "tokens": self.tokens,
            "log_probability": self.log_probability,
            "word_timestamps": self.word_timestamps,
        }

@dataclass
class NBestResult:
    """Result from N-best processing"""
    best_hypothesis: NBestHypothesis
    all_hypotheses: List[NBestHypothesis]
    agreement_score: float
    low_confidence_segments: List[int]
    alternative_word_options: Dict[int, List[str]]

    def to_dict(self) -> dict:
        return {
            "best_hypothesis": self.best_hypothesis.to_dict(),
            "all_hypotheses": [h.to_dict() for h in self.all_hypotheses],
            "agreement_score": self.agreement_score,
            "low_confidence_segments": self.low_confidence_segments,
            "alternative_word_options": self.alternative_word_options,
        }

@dataclass
class CorrectionRequest:
    """Request for error correction"""
    raw_text: str
    n_best_hypotheses: List[str]
    context: List[dict]  # Previous utterances
    audio_features: Dict
    low_confidence_segments: List[int]

@dataclass
class CorrectionResult:
    """Result from error correction"""
    corrected_text: str
    corrections_applied: List[dict]
    confidence_improvement: float
    processing_time_ms: float

@dataclass
class ErrorPattern:
    """Pattern of errors and corrections"""
    error_type: str
    error_text: str
    correction_text: str
    language: str
    frequency: int
    last_seen: datetime
    confidence: float
