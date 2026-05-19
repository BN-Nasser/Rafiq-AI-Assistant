/**
 * 
 */

const TONES = [
  'Event',
  'Event',
  'Event',
  'Event',
  'Event'
];

const TONE_PROMPTS = {
  'Event': 'Event，Event',
  'Event': 'Event，Event',
  'Event': 'Event，Event',
  'Event': 'Event，Event',
  'Event': 'Event，Event'
};

class InnerVoiceManager {
  /**
   */
  constructor(options) {
    this.sendToOpenClaw = options.sendToOpenClaw;
    this.showBubble = options.showBubble;

    this.currentBubble = null;

    this.isShowing = false;

    this.lastCheckTime = Date.now();
    this.lastTriggerTime = 0;
    this.isWaitingResponse = false;
    this.checkInterval = 3600000;
    this.triggerInterval = 3600000;
    this.lastLevel = null;
    this.lastScore = 100;
  }

  /**
   */
  onPerformanceUpdate(data) {
    const now = Date.now();

    const timeSinceLastCheck = now - this.lastCheckTime;
    if (timeSinceLastCheck < this.checkInterval) {
      if (timeSinceLastCheck % 5000 < 1000 && timeSinceLastCheck > 0) {
      }
      return;
    }

    this.lastCheckTime = now;

    if (this.isWaitingResponse) {
      return;
    }

    const timeSinceLastTrigger = now - this.lastTriggerTime;
    const shouldTriggerByLevel = this.lastLevel !== null && data.performance_level !== this.lastLevel;
    const shouldTriggerByTime = timeSinceLastTrigger > this.triggerInterval;

    if (shouldTriggerByLevel || shouldTriggerByTime) {
      this.lastLevel = data.performance_level;
      this.lastScore = data.performance_score;
      this.isWaitingResponse = true;

      this.generateInnerVoice(data);
    } else {
      if (this.lastLevel === null) {
        this.lastLevel = data.performance_level;
        this.lastScore = data.performance_score;
      }
    }
  }

  /**
   */
  async generateInnerVoice(data) {
    const score = data.performance_score || 100;
    const level = data.performance_level || 'Event';
    const cpu = data.cpu || 0;
    const memory = data.memory || 0;
    const gpu = data.gpu || 0;
    const gpu_temp = data.gpu_temp || 0;

    const tone = TONES[Math.floor(Math.random() * TONES.length)];

    const prompt = this.buildPrompt(tone, level, score, cpu, memory, gpu, gpu_temp);

    try {
      const result = await this.sendToOpenClaw(prompt);

      if (result.success) {
        this.showInnerVoiceBubble(result.reply);

        setTimeout(() => {
          this.fadeOutBubble();
        }, 10000);
      } else {
        console.error('❌ Event:', result.error);
      }
    } catch (error) {
    } finally {
      this.isWaitingResponse = false;
      this.lastTriggerTime = Date.now();
    }
  }

  /**
   */
  buildPrompt(tone, level, score, cpu, memory, gpu, gpu_temp) {
    return `Event（Event AI Event🦞），Event。

【Event】
- Event：${level}
- Event：${score.toFixed(1)}Event
- CPU: ${cpu.toFixed(1)}%
- Event：${memory.toFixed(1)}%
- GPU: ${gpu.toFixed(1)}%
- GPU Event：${gpu_temp.toFixed(0)}°C

【Event】
${TONES[tone]}

【Event】
1. Event 1 Event，20 Event
2. Event，Event
3. Event"Event"，Event
4. Event emoji

Event：
- Event："Event，Event PPT Event！😤"
- Event："CPU Event，Event～🤡"
- Event："Event？Event？🙄"
- Event："Event，Event～💕"
- Event："Event，Event...🥺"

Event：`;
  }

  /**
   */
  showInnerVoiceBubble(text) {
    const bubble = document.createElement('div');
    bubble.id = 'inner-voice-bubble';
    bubble.className = 'inner-voice-bubble';
    bubble.innerHTML = `
      <div class="inner-voice-text">${text}</div>
      <div class="inner-voice-arrow"></div>
    `;

    document.getElementById('canvas-container').appendChild(bubble);

    bubble.offsetHeight;
    bubble.classList.add('visible');

    this.currentBubble = bubble;

  }

  /**
   */
  fadeOutBubble() {
    if (!this.currentBubble) {
      return;
    }

    const bubble = this.currentBubble;

    bubble.classList.remove('visible');
    bubble.classList.add('fade-out');

    setTimeout(() => {
      if (bubble.parentNode) {
        bubble.parentNode.removeChild(bubble);
      }
      this.currentBubble = null;
      this.isShowing = false;
    }, 1000);
  }
}

export { InnerVoiceManager, TONES };
