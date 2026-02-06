import re
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, field
from .common import FillerSpan, RepetitionSpan, AudioFeatures

@dataclass
class DisfluencyConfig:
    """Configuration for disfluency detection"""
    enabled: bool = True
    remove_fillers: bool = True
    remove_repetitions: bool = True
    remove_self_corrections: bool = True
    min_filler_duration_ms: int = 50
    max_filler_duration_ms: int = 300
    languages: List[str] = field(default_factory=lambda: ["en", "hi", "gu"])

class DisfluencyDetector:
    """Detects and removes disfluencies from transcribed text"""
    
    # Multilingual filler word lists
    FILLER_WORDS = {
        "en": [
            "um", "uh", "umm", "ummm", "uhh", "uhhh",
            "like", "you know", "I mean", "okay", "ok",
            "actually", "basically", "literally", "right",
            "so", "well", "yeah", "nay"
        ],
        "hi": [
            "अच्छा", "मतलब", "तो", "की", "के",
            "सुनो", "हाँ", "नहीं", "ठीक", "चलो",
            "accha", "matlab", "thik", "haan", "nahi"
        ],
        "gu": [
            "હું", "ક્યાં", "છે", "મને", "તમને",
            "હાં", "નાહિ", "થઈ", "ચાલો", "પછી",
            "saru", "barabar"
        ],
         "mixed": [
            "um", "uh", "accha", "matlab", "like",
            "okay", "okayy",
            "umm", "uhh", "ummm"
        ]
    }
    
    ELONGATED_PATTERNS = [
        r"u+m{1,}",
        r"uh+h{1,}",
        r"ah+h{1,}",
        r"like+y{1,}",
        r"okay+y{1,}",
        r"accha+y{1,}",
    ]

    SELF_CORRECTION_PATTERNS = [
        # Repetitions
        (r"(it's|it is|they're|they are)\s+(not|n't)\s+\1", "self_correction"),
        (r"(I am|I'm)\s+(\w+)\s+\1", "self_correction"),
        # Phrase repetition: "I want I want"
        (r"(\b\w+\s+\w+\b)\s+\1", "phrase_repeat"), 
        (r"(\w{3,})\s+\1(?!\w)", "word_repeat"), # Single word repeat > 3 chars
        
        # Correction phrases
        (r"I\s+mean[t,]?\s+", "self_correction"),
        (r"actually\s*,\s*", "self_correction"),
        (r"wait\s*,\s*", "self_correction"), 
    ]
    
    def __init__(self, config: DisfluencyConfig = None):
        self.config = config or DisfluencyConfig()
        self._compile_patterns()
    
    def _compile_patterns(self) -> None:
        """Compile regex patterns for performance"""
        self.elongated_regex = re.compile(
            "|".join(self.ELONGATED_PATTERNS),
            re.IGNORECASE
        )
        # self.repetition_regex logic handled iteratively
    
    def detect_fillers(
        self,
        text: str,
        audio_duration_ms: float = 0
    ) -> List[FillerSpan]:
        """
        Detect filler words in text.
        """
        spans = []
        
        # Exact matching
        # Combine all relevant languages
        targets = []
        if "mixed" in self.FILLER_WORDS:
            targets.extend(self.FILLER_WORDS["mixed"])
        
        # Also include requested languages
        for lang in self.config.languages:
            if lang in self.FILLER_WORDS:
                targets.extend(self.FILLER_WORDS[lang])
        
        # Deduplicate
        targets = set(targets)
        
        for filler in targets:
            # Word boundary check is crucial
            pattern = r"\b" + re.escape(filler) + r"\b"
            for match in re.finditer(pattern, text, re.IGNORECASE):
                spans.append(FillerSpan(
                    start=match.start(),
                    end=match.end(),
                    text=match.group(),
                    filler_type=filler,
                    confidence=0.95,
                    correction=""
                ))
        
        # Elongated pattern matching
        for match in self.elongated_regex.finditer(text):
            spans.append(FillerSpan(
                start=match.start(),
                end=match.end(),
                text=match.group(),
                filler_type="elongated",
                confidence=0.85,
                correction=""
            ))
        
        return spans
    
    def detect_repetitions(self, text: str) -> List[RepetitionSpan]:
        """
        Detect repetitions and self-corrections.
        """
        spans = []
        
        for pattern, rep_type in self.SELF_CORRECTION_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                spans.append(RepetitionSpan(
                    start=match.start(),
                    end=match.end(),
                    text=match.group(),
                    repetition_type=rep_type,
                    correction=self._generate_correction(match.group(), rep_type)
                ))
        
        return spans
    
    def _generate_correction(self, text: str, rep_type: str) -> str:
        """Generate corrected text"""
        if rep_type == "word_repeat":
            # "Hello Hello" -> "Hello"
            parts = text.split()
            if len(parts) >= 2 and parts[0].lower() == parts[1].lower():
                return parts[0]
        
        if rep_type == "phrase_repeat":
            # "I want I want" -> "I want"
            return text[:len(text)//2].strip()

        if rep_type == "self_correction":
            # "it's not it's not" -> "it's not" (if duplicate)
            # OR "I mean" -> "" (remove)
            
            clean = text.lower().strip()
            if clean.startswith("i mean"):
                return ""
            if clean.startswith("actually"):
                return ""
                
            # Regex usually captures the whole repeated phrase for simple repeats
            # If complex, heuristic: remove the first occurrence?
            # E.g. "I am going I am going"
            mid = len(text) // 2
            if text[:mid].strip().lower() == text[mid:].strip().lower():
                return text[mid:].strip()
                
        return "" # Default: Remove it? Or keep? Doc says "correction" field.
        # If correction is empty string, it removes? 
        # In remove_disfluencies, it replaces with correction. So empty string = remove.
        # "word_repeat" -> return single word.
    
    def remove_disfluencies(
        self,
        text: str,
        filler_spans: List[FillerSpan],
        repetition_spans: List[RepetitionSpan]
    ) -> str:
        """
        Remove detected disfluencies from text.
        """
        all_spans = [
            *({"start": s.start, "end": s.end, "text": s.text, 
               "correction": s.correction, "type": "filler"} for s in filler_spans),
            *({"start": s.start, "end": s.end, "text": s.text,
               "correction": s.correction, "type": "repetition"} for s in repetition_spans)
        ]
        
        # Sort by position (reverse order)
        spans_sorted = sorted(all_spans, key=lambda x: x["start"], reverse=True)
        
        # Remove overlapping?
        # Simple approach: applied reverse, so index stable for earlier parts
        
        result = text
        for span in spans_sorted:
            # basic check to ensure we don't mess up if spans overlap heavily?
            # Assuming detector doesn't produce weird overlaps.
            result = result[:span["start"]] + span["correction"] + result[span["end"]:]
        
        # Clean up extra whitespace
        result = re.sub(r"\s+", " ", result).strip()
        
        # Clean up punctuation artifacts
        result = re.sub(r"\s*,\s*,", ",", result)
        result = re.sub(r"\s+,", ",", result)
        result = re.sub(r"^\s*[,.?!\s]+", "", result)
        result = re.sub(r"[,.?!\s]+$", "", result)
        
        return result

@dataclass
class LanguageDetectionResult:
    """Result of language detection"""
    primary_language: str
    confidence: float
    is_code_switch: bool
    language_distribution: Dict[str, float]
    code_switch_points: List[int]

class LanguageDetector:
    """Lightweight language detection for code-switching speech"""
    
    def __init__(self):
        # Language-specific character sets
        self.hindi_chars = set(
            "अआइईउऊऋऌएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह"
        )
        self.gujarati_chars = set(
            "અઆઇઈઉઊઋઌએઐઓઔકખગઘઙચછજઝઞટઠડઢણતથદધનપફબભમયરલવશષસહ"
        )
    
    def detect_per_segment(
        self,
        text: str,
        audio_features: Optional[AudioFeatures] = None,
        prev_language: Optional[str] = None
    ) -> LanguageDetectionResult:
        """Detect language for each segment"""
        
        # Character-based detection
        hindi_ratio = self._count_char_ratio(text, self.hindi_chars)
        gujarati_ratio = self._count_char_ratio(text, self.gujarati_chars)
        english_ratio = 1.0 - hindi_ratio - gujarati_ratio
        
        # Determine primary language
        languages = {
            "hi": hindi_ratio,
            "gu": gujarati_ratio,
            "en": max(0.0, english_ratio),
        }
        
        # Guard against empty sequence error in max()
        if not any(languages.values()):
             primary = "en"
        else:
             primary = max(languages, key=languages.get)
             
        confidence = languages[primary]
        
        # Check for code-switching
        is_code_switch = (
            prev_language is not None and
            prev_language != primary and
            prev_language != "mixed"
        )
        
        # Find code-switch points (dummy implementation as per doc logic mainly character based)
        code_switch_points = []
        
        return LanguageDetectionResult(
            primary_language=primary,
            confidence=confidence,
            is_code_switch=is_code_switch,
            language_distribution=languages,
            code_switch_points=code_switch_points,
        )
    
    def _count_char_ratio(self, text: str, char_set: set) -> float:
        """Count ratio of characters from a specific language"""
        count = sum(1 for c in text if c in char_set)
        return count / len(text) if text else 0.0
