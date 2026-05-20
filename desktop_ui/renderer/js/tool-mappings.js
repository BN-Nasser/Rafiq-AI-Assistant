/**
 * 
 * @author 44-99
 * @version 1.0.0
 */

/**
 * @typedef {Object} ToolMapping
 */

/** @type {Record<string, ToolMapping>} */
export const TOOL_MAPPINGS = {
  read: {
    summary: 'Event...',
    action: 'wiggle',
    effect: null,
    color: '#4CAF50'
  },
  
  write: {
    summary: 'Event...',
    action: 'bounce',
    effect: null,
    color: '#2196F3'
  },
  
  edit: {
    summary: 'Event...',
    action: 'shake',
    effect: null,
    color: '#FF9800'
  },
  
  exec: {
    summary: 'Event...',
    action: 'stretch',
    effect: 'code-rain',
    color: '#9C27B0'
  },
  
  web_fetch: {
    summary: 'Event...',
    action: 'spiral',
    effect: null,
    color: '#00BCD4'
  },
  
  browser: {
    summary: 'Event...',
    action: 'jump',
    effect: null,
    color: '#E91E63'
  },
  
  tavily_search: {
    summary: 'Event...',
    action: 'think',
    effect: null,
    color: '#3F51B5'
  },
  
  search: {
    summary: 'Event...',
    action: 'think',
    effect: null,
    color: '#3F51B5'
  },
  
  github: {
    summary: 'GitHub Event...',
    action: 'bounce',
    effect: null,
    color: '#607D8B'
  },
  
  git: {
    summary: 'Git Event...',
    action: 'wiggle',
    effect: null,
    color: '#F44336'
  },
  
  memory_search: {
    summary: 'Event...',
    action: 'think',
    effect: 'spark',
    color: '#FFC107'
  },
  
  sessions_send: {
    summary: 'Event...',
    action: 'bounce',
    effect: null,
    color: '#4CAF50'
  },
  
  default: {
    summary: 'Event...',
    action: 'wiggle',
    effect: null,
    color: '#B0C4DE'
  }
};

/**
 */
export function getToolConfig(toolName) {
  return TOOL_MAPPINGS[toolName] || TOOL_MAPPINGS.default;
}

/**
 */
export function getAllToolNames() {
  return Object.keys(TOOL_MAPPINGS);
}

/**
 */
export function hasEffect(toolName) {
  const config = getToolConfig(toolName);
  return config.effect !== null;
}

/**
 */
export function getToolColor(toolName) {
  const config = getToolConfig(toolName);
  return config.color;
}

export default TOOL_MAPPINGS;
