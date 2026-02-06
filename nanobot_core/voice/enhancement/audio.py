import numpy as np
from .common import AudioFeatures

class AudioFeatureExtractor:
    """CPU-optimized audio feature extraction"""
    
    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
    
    def extract(self, audio_chunk: np.ndarray) -> AudioFeatures:
        """Extract features from audio chunk"""
        # Ensure we have data
        if len(audio_chunk) == 0:
            return AudioFeatures(0, 0, 0, 0, 0, 1.0)

        # Convert to float32 if not already
        if audio_chunk.dtype != np.float32:
            audio_chunk = audio_chunk.astype(np.float32)
            
        energy = float(np.mean(audio_chunk ** 2))
        zero_crossings = int(np.sum(np.diff(np.sign(audio_chunk)) != 0))
        pitch = self._estimate_pitch(audio_chunk)
        duration_ms = len(audio_chunk) / self.sample_rate * 1000
        snr = self._estimate_snr(audio_chunk)
        silence_ratio = self._calculate_silence_ratio(audio_chunk)
        
        return AudioFeatures(
            energy=energy,
            zero_crossings=zero_crossings,
            pitch=pitch,
            duration_ms=duration_ms,
            snr=snr,
            silence_ratio=silence_ratio,
        )
    
    def _estimate_pitch(self, audio: np.ndarray) -> float:
        """Estimate pitch using autocorrelation (CPU-friendly)"""
        if len(audio) < 2 * self.sample_rate:
            return 0.0
        
        # Simple autocorrelation optimization
        # Downsample for speed if array is huge
        if len(audio) > 16000:
            audio_sub = audio[::2]
            rate = self.sample_rate / 2
        else:
            audio_sub = audio
            rate = self.sample_rate

        correlation = np.correlate(audio_sub, audio_sub, mode='same')
        correlation = correlation[len(correlation)//2:]
        
        # Find first peak (excluding DC)
        # Skip lag 0 and immediate neighbors
        start_idx = int(rate / 500) # Max pitch ~500Hz
        if len(correlation) < start_idx + 10:
            return 0.0
        
        peak_idx = np.argmax(correlation[start_idx:]) + start_idx
        frequency = rate / peak_idx if peak_idx > 0 else 0.0
        
        return float(frequency)
    
    def _estimate_snr(self, audio: np.ndarray) -> float:
        """Estimate signal-to-noise ratio"""
        signal_power = np.mean(audio ** 2)
        if signal_power == 0:
            return 0.0
            
        # heuristic: take bottom 10% energy frames as noise? 
        # Here we just use percentile of abs values as per doc
        noise_floor = np.percentile(np.abs(audio), 10)
        noise_power = noise_floor ** 2
        
        if noise_power == 0:
            return 60.0  # High SNR if no noise detected
        
        snr = 10 * np.log10(signal_power / noise_power)
        return float(max(0, min(60, snr)))  # Clamp to 0-60 dB
    
    def _calculate_silence_ratio(self, audio: np.ndarray) -> float:
        """Calculate ratio of silence in audio"""
        threshold = 0.02  # Silence threshold
        silent_samples = np.sum(np.abs(audio) < threshold)
        return float(silent_samples / len(audio))
