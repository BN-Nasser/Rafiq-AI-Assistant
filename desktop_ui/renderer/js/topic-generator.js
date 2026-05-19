/**
 * 
 */

const TOPIC_TYPES = {
  MEMORY_FUTURE: 'memory_future',
  MEMORY_PAST: 'memory_past',
  NEWS: 'news',
  KNOWLEDGE: 'knowledge'
};

const TOPIC_CATEGORIES = [
  'Event',
  'Event',
  'Event',
  'Event',
  'Event',
  'AI Event',
  'Event',
  'Event'
];

class TopicGenerator {
  /**
   */
  constructor(options) {
    this.sendToOpenClaw = options.sendToOpenClaw;
    this.hasTavilyAPI = options.hasTavilyAPI || false;
    this.memoryPath = options.memoryPath || '';

    this.isWaitingResponse = false;

    this.currentTopicId = null;
    this.isTopicOpened = false;

    this.memoryCache = {
      soul: '',
      memory: '',
      today: '',
      user: '',
      identity: ''
    };
  }

  /**
   */
  async generateTopic() {
    if (this.isWaitingResponse) {
      return null;
    }

    if (this.currentTopicId) {
      const oldSessionKey = `desktop-pet:${this.currentTopicId}`;
      if (window.electronAPI && window.electronAPI.deletePendingTopic) {
        await window.electronAPI.deletePendingTopic(oldSessionKey);
      }
    }

    this.currentTopicId = this.generateUUID();
    this.isTopicOpened = false;

    this.isWaitingResponse = true;

    try {
      const topicType = this.selectTopicType();
      console.log('🎯 Event:', topicType);

      await this.loadMemory();

      const prompt = this.buildPrompt(topicType);
      console.log('📝 Prompt Event:', prompt.length);

      const result = await this.sendToOpenClaw(prompt, `desktop-pet:${this.currentTopicId}`);

      if (result.success) {
        console.log('✅ Event:', result.reply.substring(0, 50) + '...');
        return result.reply;
      } else {
        console.error('❌ Event:', result.error);
        return null;
      }
    } catch (error) {
      console.error('❌ Event:', error);
      return null;
    } finally {
      this.isWaitingResponse = false;
    }
  }

  /**
   */
  generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
      const r = Math.random() * 16 | 0;
      const v = c === 'x' ? r : (r & 0x3 | 0x8);
      return v.toString(16);
    });
  }

  /**
   */
  markAsOpened() {
    this.isTopicOpened = true;
    console.log(`✅ Event (desktop-pet:${this.currentTopicId})`);
  }

  /**
   */
  getCurrentTopicId() {
    return this.currentTopicId;
  }

  /**
   */
  getFullSessionKey() {
    if (!this.currentTopicId) {
      return 'desktop-pet:default';
    }
    return `desktop-pet:${this.currentTopicId}`;
  }

  /**
   */
  selectTopicType() {
    const rand = Math.random() * 100;
    console.log(`🎲 Event：${rand.toFixed(1)}`);
    if (rand < 60) {
      if (rand < 30) {
        console.log('🎯 Event：Event - Event');
        return TOPIC_TYPES.MEMORY_FUTURE;
      } else {
        console.log('🎯 Event：Event - Event');
        return TOPIC_TYPES.MEMORY_PAST;
      }
    }
    else if (rand < 80 && this.hasTavilyAPI) {
      console.log('🎯 Event：Event');
      return TOPIC_TYPES.NEWS;
    }
    else {
      console.log('🎯 Event：Event');
      return TOPIC_TYPES.KNOWLEDGE;
    }
  }

  /**
   */
  async loadMemory() {
    if (window.electronAPI && window.electronAPI.getMemoryFiles) {
      try {
        const memory = await window.electronAPI.getMemoryFiles();
        this.memoryCache.soul = memory.soul || '';
        this.memoryCache.memory = memory.memory || '';
        this.memoryCache.today = memory.today || '';
        this.memoryCache.user = memory.user || '';
        this.memoryCache.identity = memory.identity || '';

        const hasContent = this.memoryCache.soul || this.memoryCache.memory || this.memoryCache.today || this.memoryCache.user || this.memoryCache.identity;
        if (hasContent) {
          console.log('📚 Event (SOUL + MEMORY + TODAY + USER + IDENTITY)');
        } else {
          console.warn('⚠️ Event，Event');
        }
      } catch (error) {
        console.error('❌ Event:', error);
        this.memoryCache.soul = '';
        this.memoryCache.memory = '';
        this.memoryCache.today = '';
        this.memoryCache.user = '';
        this.memoryCache.identity = '';
      }
    } else {
      console.warn('⚠️ Event API，Event');
      this.memoryCache.soul = '';
      this.memoryCache.memory = '';
      this.memoryCache.today = '';
      this.memoryCache.user = '';
      this.memoryCache.identity = '';
    }
  }

  /**
   */
  buildPrompt(topicType) {
    let memorySection = '';
    if (this.memoryCache.soul || this.memoryCache.memory || this.memoryCache.today || this.memoryCache.user || this.memoryCache.identity) {
      memorySection = `
    ${this.memoryCache.soul ? `**Event**：${this.memoryCache.soul}` : ''}
    ${this.memoryCache.user ? `**Event**：${this.memoryCache.user}` : ''}
    ${this.memoryCache.identity ? `**Event**：${this.memoryCache.identity}` : ''}
    Event：Event、Event、Event、Event、Event、Event、Event，Event emoji，20 Event`;
    } else {
      memorySection = '\n【Event】Event，Event。\n';
    }

    const basePrompt = `【Event】\n${memorySection}\n\n【Event】\n`;
    let taskSection = '';
    let issueSection = `${this.memoryCache.memory ? `Event：${this.memoryCache.memory}` : ''}
    ${this.memoryCache.today ? `Event：${this.memoryCache.today}` : ''}`;
    switch (topicType) {
      case TOPIC_TYPES.MEMORY_FUTURE:
        taskSection = `${issueSection}
        Event，Event**Event/Event**Event。`;
        break;

      case TOPIC_TYPES.MEMORY_PAST:
        taskSection = `${issueSection}
        Event，Event**Event**Event。`;
        break;

      case TOPIC_TYPES.NEWS:
        taskSection = `【Event】Event Tavily API Event（Event：tavily_search），Event。Event${TOPIC_CATEGORIES.join('、')}Event，Event/Event/Event。Event，Event。`;
        break;

      case TOPIC_TYPES.KNOWLEDGE:
        const category = TOPIC_CATEGORIES[Math.floor(Math.random() * TOPIC_CATEGORIES.length)];
        taskSection = `Event**${category}**Event，Event、Event、Event，Event、Event`;
        break;

      default:
        taskSection = `Event`;
    }

    return basePrompt + taskSection;
  }

  /**
   */
  setMemory(soul, memory, today) {
    this.memoryCache.soul = soul;
    this.memoryCache.memory = memory;
    this.memoryCache.today = today;
  }

  /**
   */
  isBusy() {
    return this.isWaitingResponse;
  }
}

export { TopicGenerator, TOPIC_TYPES, TOPIC_CATEGORIES };
