# alarm.py - Complete Proctoring Alarm System (FIXED for stereo mixer)

import threading
import time
import winsound
import sys
import os
import math

# Try to import pygame for better sound quality
try:
    import pygame
    import numpy as np
    PYGAME_AVAILABLE = True
    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
    print("[ALARM] Pygame initialized for high-quality audio")
except ImportError:
    PYGAME_AVAILABLE = False
    print("[ALARM] Pygame not available. Using winsound (still effective)")

class ProctoringAlarm:
    """Enhanced Alarm system for proctoring violations - Loud enough for 200+ students"""
    
    def __init__(self):
        self.alarm_active = False
        self.alarm_thread = None
        self.violation_count = 0
        self.last_alarm_time = 0
        self.alarm_cooldown = 3  # Minimum seconds between alarms
        
        # Pre-generate sounds if pygame is available
        if PYGAME_AVAILABLE:
            self._generate_sounds()
    
    def _generate_sounds(self):
        """Generate synthetic beep sounds at maximum volume using numpy"""
        try:
            sample_rate = 44100
            
            # Helper to create stereo sound
            def create_stereo_sound(frequency, duration):
                samples = int(sample_rate * duration)
                t = np.linspace(0, duration, samples, False)
                # Create mono wave
                mono_wave = 0.5 * np.sin(frequency * 2 * np.pi * t)
                # Convert to stereo (2-dimensional)
                stereo_wave = np.zeros((samples, 2), dtype=np.float32)
                stereo_wave[:, 0] = mono_wave  # Left channel
                stereo_wave[:, 1] = mono_wave  # Right channel
                # Convert to int16
                stereo_int16 = (stereo_wave * 32767).astype(np.int16)
                return stereo_int16
            
            # Create different sounds
            self.warning_sound = create_stereo_sound(800, 0.3)
            self.violation_sound = create_stereo_sound(1200, 0.4)
            self.cheating_sound = create_stereo_sound(2000, 0.5)
            
            # Create siren sound (sweeping frequency)
            duration = 2.0
            samples = int(sample_rate * duration)
            t = np.linspace(0, duration, samples, False)
            # Sweep frequency from 800 to 2500 Hz
            freq = 800 + (1700 * t / duration)
            mono_wave = 0.5 * np.sin(2 * np.pi * freq * t)
            # Convert to stereo
            stereo_wave = np.zeros((samples, 2), dtype=np.float32)
            stereo_wave[:, 0] = mono_wave
            stereo_wave[:, 1] = mono_wave
            self.siren_sound = (stereo_wave * 32767).astype(np.int16)
            
            print("[ALARM] Sounds generated successfully")
        except Exception as e:
            print(f"[ALARM] Could not generate sounds: {e}")
    
    def play_loud_beep_winsound(self, frequency=2000, duration=1000, repeats=3):
        """Play LOUD beep using winsound (Windows native)"""
        for _ in range(repeats):
            winsound.Beep(frequency, duration)
            time.sleep(0.2)
    
    def play_siren_winsound(self):
        """Play siren using winsound"""
        for _ in range(3):
            # Rising siren
            for freq in range(800, 2000, 100):
                winsound.Beep(freq, 50)
            # Falling siren
            for freq in range(2000, 800, -100):
                winsound.Beep(freq, 50)
            time.sleep(0.1)
    
    def play_warning_pygame(self):
        """Play warning sound using pygame (high quality)"""
        if PYGAME_AVAILABLE and hasattr(self, 'warning_sound'):
            try:
                sound = pygame.sndarray.make_sound(self.warning_sound)
                sound.set_volume(1.0)
                sound.play()
                time.sleep(0.4)
            except Exception as e:
                print(f"[ALARM] Pygame error, using winsound: {e}")
                self.play_loud_beep_winsound(800, 300, 2)
        else:
            self.play_loud_beep_winsound(800, 300, 2)
    
    def play_violation_pygame(self):
        """Play violation sound using pygame"""
        if PYGAME_AVAILABLE and hasattr(self, 'violation_sound'):
            try:
                for _ in range(3):
                    sound = pygame.sndarray.make_sound(self.violation_sound)
                    sound.set_volume(1.0)
                    sound.play()
                    time.sleep(0.3)
            except Exception as e:
                print(f"[ALARM] Pygame error, using winsound: {e}")
                self.play_loud_beep_winsound(1200, 400, 3)
        else:
            self.play_loud_beep_winsound(1200, 400, 3)
    
    def play_cheating_pygame(self):
        """Play cheating sound using pygame"""
        if PYGAME_AVAILABLE and hasattr(self, 'cheating_sound'):
            try:
                for _ in range(5):
                    sound = pygame.sndarray.make_sound(self.cheating_sound)
                    sound.set_volume(1.0)
                    sound.play()
                    time.sleep(0.2)
            except Exception as e:
                print(f"[ALARM] Pygame error, using winsound: {e}")
                self.play_loud_beep_winsound(2000, 500, 5)
        else:
            self.play_loud_beep_winsound(2000, 500, 5)
    
    def play_siren_pygame(self):
        """Play siren using pygame"""
        if PYGAME_AVAILABLE and hasattr(self, 'siren_sound'):
            try:
                sound = pygame.sndarray.make_sound(self.siren_sound)
                sound.set_volume(1.0)
                sound.play()
                time.sleep(2.0)
            except Exception as e:
                print(f"[ALARM] Pygame error, using winsound: {e}")
                self.play_siren_winsound()
        else:
            self.play_siren_winsound()
    
    def play_warning_sound(self):
        """Play warning sound (low risk) - Noticeable but not alarming"""
        print("\n⚠️⚠️⚠️ WARNING: Cheating behavior detected! ⚠️⚠️⚠️")
        self.play_warning_pygame()
    
    def play_violation_sound(self):
        """Play violation sound (medium risk) - Clear alert"""
        print("\n🚨🚨🚨 VIOLATION ALERT: Suspicious behavior detected! 🚨🚨🚨")
        self.play_violation_pygame()
    
    def play_cheating_sound(self):
        """Play cheating alarm (high risk) - Loud enough for entire classroom"""
        print("\n🔴🔴🔴🔴🔴 CHEATING DETECTED! 🔴🔴🔴🔴🔴")
        print("🔴 IMMEDIATE ATTENTION REQUIRED! 🔴")
        
        # Multiple alarm patterns
        self.play_siren_pygame()
        self.play_cheating_pygame()
        self.play_siren_pygame()
    
    def play_mass_alert(self):
        """Mass alert for widespread cheating - For 500+ students"""
        print("\n🔴🔴🔴🔴🔴 MASSIVE CHEATING ALERT! ENTIRE CLASSROOM NOTIFIED! 🔴🔴🔴🔴🔴")
        
        if PYGAME_AVAILABLE and hasattr(self, 'siren_sound'):
            try:
                # Extended siren
                for _ in range(3):
                    sound = pygame.sndarray.make_sound(self.siren_sound)
                    sound.set_volume(1.0)
                    sound.play()
                    time.sleep(2.0)
                
                # Rapid fire alarm
                for _ in range(10):
                    sound = pygame.sndarray.make_sound(self.cheating_sound)
                    sound.set_volume(1.0)
                    sound.play()
                    time.sleep(0.1)
            except Exception as e:
                print(f"[ALARM] Pygame error, using winsound: {e}")
                self._play_mass_alert_winsound()
        else:
            self._play_mass_alert_winsound()
    
    def _play_mass_alert_winsound(self):
        """Mass alert using winsound"""
        for _ in range(5):
            for freq in range(800, 2500, 150):
                winsound.Beep(freq, 100)
            for freq in range(2500, 800, -150):
                winsound.Beep(freq, 100)
            time.sleep(0.1)
    
    def trigger_alarm(self, risk_level, violation_type):
        """
        Trigger alarm based on risk level
        risk_level: 'low', 'medium', 'high'
        violation_type: 'gaze_away', 'head_turn', 'no_face', 'multi_face'
        """
        current_time = time.time()
        
        # Prevent alarm spam (cooldown)
        if current_time - self.last_alarm_time < self.alarm_cooldown:
            return
        
        self.last_alarm_time = current_time
        self.violation_count += 1
        
        # Different alarm patterns for different violations
        if risk_level == 'high':
            print("=" * 80)
            print(f"🔴🔴🔴 HIGH RISK ALERT! {violation_type.upper()} DETECTED! 🔴🔴🔴")
            print(f"🔴 Alarm #{self.violation_count} - Immediate attention required!")
            print("=" * 80)
            self.play_cheating_sound()
            
        elif risk_level == 'medium':
            print("=" * 80)
            print(f"🚨🚨 MEDIUM RISK ALERT! {violation_type.upper()} detected! 🚨🚨")
            print(f"🚨 Alarm #{self.violation_count} - Please check student behavior")
            print("=" * 80)
            self.play_violation_sound()
            
        else:  # low risk
            print(f"⚠️ WARNING: {violation_type.upper()} detected (Alarm #{self.violation_count})")
            self.play_warning_sound()
    
    def trigger_mass_alert(self, violation_type="MULTIPLE_CHEATING"):
        """Trigger alarm for widespread cheating - For 500+ students"""
        current_time = time.time()
        
        if current_time - self.last_alarm_time < self.alarm_cooldown:
            return
        
        self.last_alarm_time = current_time
        self.violation_count += 1
        
        print("=" * 80)
        print(f"🔴🔴🔴🔴🔴 MASS ALERT! {violation_type} DETECTED! 🔴🔴🔴🔴🔴")
        print(f"🔴 This alarm is designed to be heard by 500+ students!")
        print(f"🔴 Alarm #{self.violation_count} - Full classroom intervention required!")
        print("=" * 80)
        
        self.play_mass_alert()
    
    def continuous_alarm(self, duration=15):
        """Continuous alarm for persistent cheating (LOUD and LONG)"""
        print("🔴🔴🔴 CONTINUOUS CHEATING ALARM ACTIVATED! 🔴🔴🔴")
        print(f"🔴 This alarm will sound for {duration} seconds! 🔴")
        
        end_time = time.time() + duration
        
        if PYGAME_AVAILABLE and hasattr(self, 'siren_sound'):
            try:
                while time.time() < end_time:
                    sound = pygame.sndarray.make_sound(self.siren_sound)
                    sound.set_volume(1.0)
                    sound.play()
                    time.sleep(2.0)
                    if time.time() >= end_time:
                        break
            except Exception:
                self._continuous_alarm_winsound(duration)
        else:
            self._continuous_alarm_winsound(duration)
    
    def _continuous_alarm_winsound(self, duration):
        """Continuous alarm using winsound"""
        end_time = time.time() + duration
        while time.time() < end_time:
            for freq in range(1000, 2500, 200):
                winsound.Beep(freq, 200)
                if time.time() >= end_time:
                    break
            for freq in range(2500, 1000, -200):
                winsound.Beep(freq, 200)
                if time.time() >= end_time:
                    break
    
    def stop_alarm(self):
        """Stop any currently playing alarm"""
        print("[ALARM] Stopping alarm...")
        if PYGAME_AVAILABLE:
            pygame.mixer.stop()
    
    def reset(self):
        """Reset alarm state"""
        print(f"[ALARM] Resetting alarm system. Total alarms triggered: {self.violation_count}")
        self.violation_count = 0
        self.last_alarm_time = 0
    
    def get_alarm_statistics(self):
        """Get alarm statistics"""
        return {
            'total_alarms': self.violation_count,
            'last_alarm_time': self.last_alarm_time,
            'alarm_cooldown': self.alarm_cooldown,
            'pygame_available': PYGAME_AVAILABLE,
        }
    
    def test_alarm_sequence(self):
        """Test all alarm sounds in sequence"""
        print("\n" + "=" * 80)
        print("TESTING ALARM SYSTEM - LOUD SOUNDS AHEAD!")
        print("=" * 80)
        
        print("\n[1/5] Testing WARNING sound...")
        self.play_warning_sound()
        time.sleep(1)
        
        print("\n[2/5] Testing VIOLATION sound...")
        self.play_violation_sound()
        time.sleep(1)
        
        print("\n[3/5] Testing CHEATING sound...")
        self.play_cheating_sound()
        time.sleep(1)
        
        print("\n[4/5] Testing MASS ALERT...")
        self.play_mass_alert()
        time.sleep(1)
        
        print("\n[5/5] Testing CONTINUOUS ALARM (5 seconds)...")
        self.continuous_alarm(5)
        
        print("\n" + "=" * 80)
        print("All alarm tests completed!")
        print("=" * 80)


# =========================================================
# QUICK TEST FUNCTION
# =========================================================

def quick_test():
    """Quick test to verify alarm is working"""
    alarm = ProctoringAlarm()
    print("\n🔔 Testing alarm system...")
    print("You should hear a series of beeps/alarms")
    print("If you don't hear anything, check your system volume\n")
    
    time.sleep(1)
    alarm.play_warning_sound()
    time.sleep(1)
    alarm.play_violation_sound()
    
    print("\n✅ Alarm test completed!")
    print(f"Alarm statistics: {alarm.get_alarm_statistics()}")


if __name__ == "__main__":
    # Run full test sequence
    test_alarm = ProctoringAlarm()
    test_alarm.test_alarm_sequence()
    
    print("\n" + "=" * 80)
    print("To use this alarm in your proctoring system, import it:")
    print("  from alarm import ProctoringAlarm")
    print("  alarm = ProctoringAlarm()")
    print("  alarm.trigger_alarm('high', 'gaze_away')")
    print("=" * 80)