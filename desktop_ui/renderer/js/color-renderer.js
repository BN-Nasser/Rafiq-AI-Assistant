/**
 */

import * as THREE from 'three';

const PERFORMANCE_COLORS = [
  0xFF0000,
  0xFF8C00,
  0xFFE500,
  0x4A90E2,
];

const LEVEL_NAMES = ['Event', 'Event', 'Event', 'Event'];

class ColorRenderer {
  constructor(pet) {
    this.pet = pet;
    this.currentLevel = 'Event';
    this.currentColor = PERFORMANCE_COLORS[3];
  }
  
  getColorForLevel(level) {
    const index = LEVEL_NAMES.indexOf(level);
    if (index === -1) return PERFORMANCE_COLORS[4];
    return PERFORMANCE_COLORS[index];
  }
  
  updateColor(level) {
    if (level === this.currentLevel) return;
    
    this.currentLevel = level;
    const targetColor = this.getColorForLevel(level);
    this.currentColor = targetColor;
    this.applyColor(targetColor);
  }
  
  applyColor(color) {
    const targetColor = new THREE.Color(color);
    const applyToMesh = (mesh) => {
      if (!mesh) return;
      if (mesh.material && mesh.material.color) {
        mesh.material.color.lerp(targetColor, 0.9);
      }
      if (mesh.children) {
        mesh.children.forEach(child => applyToMesh(child));
      }
    };
    applyToMesh(this.pet);
  }
  

  colorToHex(color) {
    return '#' + color.toString(16).padStart(6, '0').toUpperCase();
  }
  

  getCurrentLevel() {
    return this.currentLevel;
  }
  

  getCurrentColor() {
    return this.currentColor;
  }
}

export { ColorRenderer, PERFORMANCE_COLORS, LEVEL_NAMES };
