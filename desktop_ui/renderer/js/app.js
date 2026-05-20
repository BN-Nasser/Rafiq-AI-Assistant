window.addEventListener('error', (event) => {
  console.error('❌ Global Error:', event.message);
  console.error('Stack:', event.error?.stack);
});

window.addEventListener('unhandledrejection', (event) => {
  console.error('❌ Unhandled Rejection:', event.reason);
});

console.log('🦞 [app.js] Module loading...');

import * as THREE from 'three';
import { TopicGenerator } from './topic-generator.js';
import { ColorRenderer } from './color-renderer.js';
import { InnerVoiceManager } from './inner-voice.js';
import { ModelLoader } from './model-loader.js';
import { ParticleSystemManagerEnhanced, CodeRainParticle } from './particle-system-enhanced.js';
import { MinimalGatewayClient } from './gateway/minimal-gateway-client.js';
import { getToolConfig, getToolColor } from './tool-mappings.js';
import { initGatewayConnection } from './app-gateway-init.js';
import { RafiqEcosystem } from './rafiq-ecosystem.js';

console.log('✅ [app.js] Modules loaded');

let scene, camera, renderer, pet;
let petParts = {};
let modelLoader = null;
let mixer = null;
let petAnimations = [];
let currentAction = null;
let colorRenderer = null;
let frameCount = 0;

function updateCursor(cursorType) {
  const canvas = renderer?.domElement;
  if (canvas) {
    canvas.style.cursor = cursorType;
  }
}

const CHARACTER_CONFIGS = {
  knight: { id: 'knight', name: 'رفيق (فارس) 🛡️', file: 'models/knight.glb', scale: 1.0 },
  barbarian: { id: 'barbarian', name: 'رفيق (بربري) 🪓', file: 'models/barbarian.glb', scale: 1.0 },
  mage: { id: 'mage', name: 'رفيق (ساحر) 🧙‍♂️', file: 'models/mage.glb', scale: 1.0 },
  rogue: { id: 'rogue', name: 'رفيقة (لصة) 🗡️', file: 'models/rogue.glb', scale: 1.0 }
};

let activeCharacters = [];
let animationClips = {};
let isSquadMode = false;

// Idle Auto-Home Settings
let lastInteractionTime = Date.now();
const IDLE_TIMEOUT_MS = 25000; // 25 seconds before automatically going home for faster testing
let isAtHome = false;

let particleManager = null;
let innerVoiceManager = null;
let topicGenerator = null;
let websocket = null;
let gatewayClient = null;
let ecosystem = null;
let isRotating = false;
let rotateStartX = 0, rotateStartY = 0;
let isActionInProgress = false;
let targetMousePos = new THREE.Vector3(0, 0.6, 5);
let cameraBaseZ = 5;
let cameraFloatOffset = 0;
let cameraFloatTime = 0;
let petWrapper = null;
let currentToolState = null;
let toolActionInterval = null;
let currentToolEffect = null;

async function loadGLBModel() {
  modelLoader = new ModelLoader();
  petWrapper = new THREE.Group();
  scene.add(petWrapper);
  
  try {
    // 1. Load Animation files
    console.log('🎬 Loading animation libraries...');
    const generalGLTF = await modelLoader.load('models/anim_general.glb');
    const movementGLTF = await modelLoader.load('models/anim_movement.glb');
    
    // Cache the animation clips and filter out head-bone tracks to prevent conflict with manual head tracking
    const filterHeadTracks = (clip) => {
      clip.tracks = clip.tracks.filter(track => {
        const nameLower = track.name.toLowerCase();
        const isHead = nameLower.includes('head.') || nameLower.endsWith('/head.quaternion') || nameLower.endsWith('/head.position');
        return !isHead;
      });
      return clip;
    };

    if (generalGLTF.animations) {
      generalGLTF.animations.forEach(clip => {
        const filtered = filterHeadTracks(clip);
        if (clip.name.includes('Idle_A')) {
          animationClips['idle'] = filtered;
          animationClips['sleep'] = filtered; // Avoid buggy sitting/death animation
        }
        if (clip.name.includes('Idle_B')) animationClips['rest'] = filtered;
        if (clip.name.includes('Interact')) animationClips['interact'] = filtered;
        if (clip.name.includes('Hit_A')) animationClips['hit'] = filtered;
      });
    }
    if (movementGLTF.animations) {
      movementGLTF.animations.forEach(clip => {
        const filtered = filterHeadTracks(clip);
        if (clip.name.includes('Walking_A')) animationClips['walk'] = filtered;
        if (clip.name.includes('Running_A')) animationClips['run'] = filtered;
      });
    }
    console.log('✅ Animation libraries loaded & filtered:', Object.keys(animationClips));
    
    // 2. Load default character (Knight)
    await addCharacterToScene('knight');
    
    if (particleManager) {
      particleManager.triggerEffect('idle', petWrapper.position);
    }
  } catch (error) {
    console.error('Error in loadGLBModel:', error);
    createPetFallback();
  }
}

async function addCharacterToScene(id) {
  const config = CHARACTER_CONFIGS[id];
  if (!config) return;
  if (activeCharacters.some(c => c.id === id)) return;
  
  try {
    const gltf = await modelLoader.load(config.file);
    const mesh = modelLoader.setup(gltf, {
      scale: config.scale,
      position: { x: 0, y: -0.8, z: 0 },
      rotation: { x: 0, y: -Math.PI / 2, z: 0 },
      color: null,
      useFlatColor: false
    });
    mesh.userData.groundY = -0.8;
    
    petWrapper.add(mesh);
    const mixerInstance = new THREE.AnimationMixer(mesh);
    const charObj = {
      id: id,
      name: config.name,
      mesh: mesh,
      mixer: mixerInstance,
      animations: gltf.animations, // Store animations!
      currentAction: null,
      state: 'idle',
      headBone: mesh.getObjectByName('head') || mesh.getObjectByName('Head')
    };
    
    activeCharacters.push(charObj);
    
    // Greet immediately!
    playCharacterAnimation(charObj, 'interact', 0);
    setWeaponsVisible(charObj, true);
    showBubble(`أهلاً بك يا صديقي! أنا ${config.name}، رفيقك الذكي في العمل! 👋🛡️`, false, 'topic');
    
    setTimeout(() => {
      if (activeCharacters.includes(charObj) && charObj.state === 'idle') {
        playCharacterAnimation(charObj, 'idle', 0.4);
        setWeaponsVisible(charObj, false);
      }
    }, 2500);

    rearrangeCharacters();
    updateActiveUIClasses();

    // Trigger magical teleportation spark at character position
    if (particleManager) {
      particleManager.triggerEffect('spark', mesh.position);
    }
  } catch (err) {
    console.error(`Failed to load character ${id}:`, err);
  }
}

function removeCharacterFromScene(id) {
  const index = activeCharacters.findIndex(c => c.id === id);
  if (index !== -1) {
    const char = activeCharacters[index];
    
    // Trigger dismissal pulse at character position
    if (particleManager && char.mesh) {
      particleManager.triggerEffect('pulse', char.mesh.position);
    }

    petWrapper.remove(char.mesh);
    activeCharacters.splice(index, 1);
    rearrangeCharacters();
    updateActiveUIClasses();
  }
}

async function toggleCharacter(id) {
  if (isSquadMode) {
    if (activeCharacters.some(c => c.id === id)) {
      if (activeCharacters.length > 1) {
        removeCharacterFromScene(id);
      } else {
        showBubble("At least one character must be active! 🛡️", false, 'topic');
      }
    } else {
      await addCharacterToScene(id);
    }
  } else {
    if (activeCharacters.length === 1 && activeCharacters[0].id === id) return;
    
    while (activeCharacters.length > 0) {
      const char = activeCharacters.pop();
      petWrapper.remove(char.mesh);
    }
    await addCharacterToScene(id);
  }
}

function rearrangeCharacters() {
  const N = activeCharacters.length;
  if (N === 0) return;
  
  const spacing = 0.55;
  activeCharacters.forEach((char, i) => {
    const targetX = (i - (N - 1) / 2) * spacing;
    char.mesh.position.x = targetX;
    
    const countScale = N === 1 ? 1.0 : (N === 2 ? 0.85 : 0.7);
    char.mesh.scale.setScalar(CHARACTER_CONFIGS[char.id].scale * countScale);
  });
  
  pet = activeCharacters[0]?.mesh || null;
}

function isDefaultWeaponForChar(charId, meshName) {
  if (charId === 'knight') {
    return meshName === 'Round_Shield' || meshName === '1H_Sword';
  } else if (charId === 'barbarian') {
    return meshName === 'Barbarian_Round_Shield' || meshName === '2H_Axe';
  } else if (charId === 'mage') {
    return meshName === '2H_Staff';
  } else if (charId === 'rogue') {
    return meshName === 'Knife_Offhand' || meshName === 'Knife';
  }
  return false;
}

function setWeaponsVisible(char, visible) {
  if (!char || !char.mesh) return;
  const slotL = char.mesh.getObjectByName('handslotl') || char.mesh.getObjectByName('handslot.l') || char.mesh.getObjectByName('handslot_l');
  const slotR = char.mesh.getObjectByName('handslotr') || char.mesh.getObjectByName('handslot.r') || char.mesh.getObjectByName('handslot_r');
  
  const applyVisibility = (slot, show) => {
    if (!slot) return;
    slot.children.forEach(c => {
      if (show) {
        c.visible = isDefaultWeaponForChar(char.id, c.name);
      } else {
        c.visible = false;
      }
    });
  };

  applyVisibility(slotL, visible);
  applyVisibility(slotR, visible);
}

function playCharacterAnimation(char, animName, duration = 0.4) {
  if (!char || !char.mixer) return;
  
  console.log(`[Animation] Request play animation "${animName}" for "${char.id}" (current: "${char.currentAction ? char.currentAction.getClip().name : 'none'}")`);
  
  // Weapons only disappear when sleeping
  if (animName === 'sleep') {
    setWeaponsVisible(char, false);
  } else {
    setWeaponsVisible(char, true);
  }
  
  let clip;
  if (char.id === 'yeti' && char.animations && char.animations.length > 0) {
    clip = char.animations.find(a => a.name === animName) || 
           char.animations.find(a => a.name === 'Idle') || 
           char.animations[0];
  } else {
    if (!animationClips[animName]) {
      console.warn(`[Animation] Library clip not found for "${animName}"`);
      return;
    }
    clip = animationClips[animName];
  }
  
  if (!clip) return;
  
  const newAction = char.mixer.clipAction(clip);
  
  if (animName === 'run') {
    newAction.timeScale = 1.35;
  } else if (animName === 'walk') {
    newAction.timeScale = 1.0;
  } else {
    newAction.timeScale = 1.0;
  }
  
  if (char.currentAction) {
    if (char.currentAction === newAction) {
      newAction.play();
      newAction.enabled = true;
      newAction.setEffectiveWeight(1);
      return;
    }
    newAction.reset();
    newAction.play();
    newAction.enabled = true;
    newAction.setEffectiveWeight(1);
    char.currentAction.crossFadeTo(newAction, duration, true);
  } else {
    newAction.reset();
    newAction.play();
    newAction.enabled = true;
    newAction.setEffectiveWeight(1);
  }
  char.currentAction = newAction;
  console.log(`[Animation] Now playing "${clip.name}"`);
}

function playAllCharactersAnimation(animName, duration = 0.4) {
  activeCharacters.forEach(char => {
    playCharacterAnimation(char, animName, duration);
  });
}

function createPetFallback() {
  pet = new THREE.Group();
  const mainColor = 0xFF4444;
  const accentColor = 0xFF9999;
  const white = 0xFFFFFF;
  const darkPupil = 0x1a1a2e;
  pet.position.y = 0;

  const cephalothoraxGeometry = new THREE.SphereGeometry(0.95, 48, 48);
  cephalothoraxGeometry.scale(1.0, 0.85, 0.95);
  cephalothoraxGeometry.computeVertexNormals();
  const cephalothoraxMaterial = new THREE.MeshPhongMaterial({ color: mainColor, shininess: 90, specular: 0x444444 });
  const cephalothorax = new THREE.Mesh(cephalothoraxGeometry, cephalothoraxMaterial);
  pet.add(cephalothorax);
  petParts.cephalothorax = cephalothorax;

  const abdomenSizes = [0.65, 0.5, 0.35];
  for (let i = 0; i < 3; i++) {
    const size = abdomenSizes[i];
    const segmentGeometry = new THREE.SphereGeometry(size, 32, 32);
    segmentGeometry.scale(0.9, 0.8, 0.8);
    segmentGeometry.computeVertexNormals();
    const segmentMaterial = new THREE.MeshPhongMaterial({ color: mainColor, shininess: 85, specular: 0x444444 });
    const segment = new THREE.Mesh(segmentGeometry, segmentMaterial);
    segment.position.set(0, -0.65 - i * 0.45, -0.1);
    pet.add(segment);
    petParts[`abdomen${i}`] = segment;
  }

  const tailMaterial = new THREE.MeshPhongMaterial({ color: mainColor, shininess: 80, specular: 0x333333, side: THREE.DoubleSide });
  const tailShape = new THREE.Shape();
  tailShape.moveTo(0, 0);
  tailShape.quadraticCurveTo(0.4, -0.3, 0.3, -0.6);
  tailShape.quadraticCurveTo(0, -0.45, -0.3, -0.6);
  tailShape.quadraticCurveTo(-0.4, -0.3, 0, 0);
  const tailGeometry = new THREE.ShapeGeometry(tailShape);
  tailGeometry.computeVertexNormals();
  const tail = new THREE.Mesh(tailGeometry, tailMaterial);
  tail.position.set(0, -1.7, -0.15);
  pet.add(tail);
  petParts.tail = tail;

  const eyeballGeometry = new THREE.SphereGeometry(0.13, 32, 32);
  const eyeballMaterial = new THREE.MeshPhongMaterial({ color: white, shininess: 100, specular: 0x555555 });
  const leftEyeball = new THREE.Mesh(eyeballGeometry, eyeballMaterial);
  leftEyeball.position.set(-0.42, 0.25, 0.72);
  pet.add(leftEyeball);
  petParts.leftEyeball = leftEyeball;
  const rightEyeball = new THREE.Mesh(eyeballGeometry, eyeballMaterial);
  rightEyeball.position.set(0.42, 0.25, 0.72);
  pet.add(rightEyeball);
  petParts.rightEyeball = rightEyeball;

  const pupilGeometry = new THREE.SphereGeometry(0.07, 24, 24);
  const pupilMaterial = new THREE.MeshBasicMaterial({ color: darkPupil });
  const leftPupil = new THREE.Mesh(pupilGeometry, pupilMaterial);
  leftPupil.position.set(0, 0.02, 0.09);
  leftEyeball.add(leftPupil);
  petParts.leftPupil = leftPupil;
  const rightPupil = new THREE.Mesh(pupilGeometry, pupilMaterial);
  rightPupil.position.set(0, 0.02, 0.09);
  rightEyeball.add(rightPupil);
  petParts.rightPupil = rightPupil;

  const highlightGeometry = new THREE.SphereGeometry(0.02, 12, 12);
  const highlightMaterial = new THREE.MeshBasicMaterial({ color: white });
  const leftHighlight = new THREE.Mesh(highlightGeometry, highlightMaterial);
  leftHighlight.position.set(0.05, 0.07, 0.1);
  leftEyeball.add(leftHighlight);
  const rightHighlight = new THREE.Mesh(highlightGeometry, highlightMaterial);
  rightHighlight.position.set(0.05, 0.07, 0.1);
  rightEyeball.add(rightHighlight);

  const blushGeometry = new THREE.SphereGeometry(0.1, 20, 20);
  blushGeometry.scale(1.3, 0.6, 0.7);
  blushGeometry.computeVertexNormals();
  const blushMaterial = new THREE.MeshPhongMaterial({ color: accentColor, transparent: true, opacity: 0.5, shininess: 70 });
  const leftBlush = new THREE.Mesh(blushGeometry, blushMaterial);
  leftBlush.position.set(-0.65, 0.05, 0.78);
  pet.add(leftBlush);
  petParts.leftBlush = leftBlush;
  const rightBlush = new THREE.Mesh(blushGeometry, blushMaterial);
  rightBlush.position.set(0.65, 0.05, 0.78);
  pet.add(rightBlush);
  petParts.rightBlush = rightBlush;

  const mouthGeometry = new THREE.TorusGeometry(0.07, 0.02, 8, 16, Math.PI);
  const mouthMaterial = new THREE.MeshBasicMaterial({ color: 0x883344 });
  const mouth = new THREE.Mesh(mouthGeometry, mouthMaterial);
  mouth.position.set(0, -0.05, 0.95);
  mouth.rotation.x = Math.PI;
  pet.add(mouth);
  petParts.mouth = mouth;

  const createClaw = (size, side) => {
    const clawGroup = new THREE.Group();
    const armGeometry = new THREE.CylinderGeometry(0.06 * size, 0.09 * size, 0.45 * size, 16);
    const armMaterial = new THREE.MeshPhongMaterial({ color: mainColor, shininess: 85, specular: 0x444444 });
    const arm = new THREE.Mesh(armGeometry, armMaterial);
    arm.position.y = -0.15 * size;
    arm.position.x = side * 0.03 * size;
    arm.position.z = -0.03 * size;
    arm.rotation.z = side * 0.15;
    arm.rotation.x = 0.03;
    clawGroup.add(arm);
    const palmGroup = new THREE.Group();
    palmGroup.position.y = -0.375 * size;
    palmGroup.position.x = side * 0.06 * size;
    palmGroup.position.z = 0.0 * size;
    palmGroup.rotation.x = 0.05;
    palmGroup.rotation.z = side * 0.05;
    clawGroup.add(palmGroup);
    const palmGeometry = new THREE.SphereGeometry(0.11 * size, 20, 20);
    palmGeometry.scale(1, 1.0, 0.7);
    palmGeometry.computeVertexNormals();
    const palmMaterial = new THREE.MeshPhongMaterial({ color: mainColor, shininess: 85, specular: 0x444444 });
    const palm = new THREE.Mesh(palmGeometry, palmMaterial);
    palm.position.y = -0.11 * size;
    palmGroup.add(palm);
    return clawGroup;
  };

  const leftClaw = createClaw(1.1, -1);
  leftClaw.position.set(-0.55, -0.53, 0.36);
  leftClaw.rotation.z = 0.1;
  leftClaw.rotation.y = 0.03;
  pet.add(leftClaw);
  petParts.leftClaw = leftClaw;
  const rightClaw = createClaw(1.1, 1);
  rightClaw.position.set(0.55, -0.53, 0.36);
  rightClaw.rotation.z = -0.1;
  rightClaw.rotation.y = -0.03;
  pet.add(rightClaw);
  petParts.rightClaw = rightClaw;

  const antennaGeometry = new THREE.CylinderGeometry(0.015, 0.025, 0.7, 12);
  const antennaMaterial = new THREE.MeshPhongMaterial({ color: accentColor, shininess: 80 });
  const leftAntenna = new THREE.Mesh(antennaGeometry, antennaMaterial);
  leftAntenna.position.set(-0.4, 0.65, 0.7);
  leftAntenna.rotation.z = 0.3;
  leftAntenna.rotation.x = -0.15;
  pet.add(leftAntenna);
  petParts.leftAntenna = leftAntenna;
  const rightAntenna = new THREE.Mesh(antennaGeometry, antennaMaterial);
  rightAntenna.position.set(0.4, 0.65, 0.7);
  rightAntenna.rotation.z = -0.3;
  rightAntenna.rotation.x = -0.15;
  pet.add(rightAntenna);
  petParts.rightAntenna = rightAntenna;

  const legGeometry = new THREE.CapsuleGeometry(0.035, 0.2, 8, 8);
  const legMaterial = new THREE.MeshPhongMaterial({ color: accentColor, shininess: 75 });
  const legXPositions = [-0.62, -0.48, -0.34];
  const legYPositions = [-0.65, -1.1, -1.55];
  for (let i = 0; i < 3; i++) {
    const leftLeg = new THREE.Mesh(legGeometry, legMaterial);
    leftLeg.position.set(legXPositions[i], legYPositions[i], -0.08);
    leftLeg.rotation.z = -0.3;
    leftLeg.rotation.x = -0.1;
    pet.add(leftLeg);
    petParts[`leftLeg${i}`] = leftLeg;
    const rightLeg = new THREE.Mesh(legGeometry, legMaterial);
    rightLeg.position.set(-legXPositions[i], legYPositions[i], -0.08);
    rightLeg.rotation.z = 0.3;
    rightLeg.rotation.x = -0.1;
    pet.add(rightLeg);
    petParts[`rightLeg${i}`] = rightLeg;
  }

  petWrapper = new THREE.Group();
  petWrapper.add(pet);
  scene.add(petWrapper);
  if (particleManager) {
    particleManager.triggerEffect('idle', petWrapper.position);
  }
}

async function initModules() {
  colorRenderer = new ColorRenderer(pet);
  particleManager = new ParticleSystemManagerEnhanced(scene);
  innerVoiceManager = new InnerVoiceManager({
    sendToOpenClaw: async (message) => {
      if (websocket?.readyState === WebSocket.OPEN) {
        websocket.send(JSON.stringify(message));
      }
    },
    showBubble: (message, autoHide) => {
      showBubble(message, autoHide);
    }
  });
  const initTopicGenerator = async () => {
    const hasTavilyAPI = await window.electronAPI?.hasTavilyAPIKey?.() || false;
    topicGenerator = new TopicGenerator({
      sendToOpenClaw: async (prompt, sessionKey) => {
        if (window.electronAPI?.sendToOpenClaw) {
          return await window.electronAPI.sendToOpenClaw(prompt, sessionKey);
        }
        return { success: false, error: 'IPC not available' };
      },
      showBubble: (message, autoHide = true) => {
        showBubble(message, autoHide, 'topic');
      },
      hasTavilyAPI: hasTavilyAPI,
      memoryPath: ''
    });
  };
  await initTopicGenerator();

  // Initialize Ecosystem (Disabled - only one animal now)
  // ecosystem = new RafiqEcosystem(scene, showBubble);
  // await ecosystem.init(THREE, modelLoader);
}

let isLeftButtonDown = false;
let isLeftDragging = false;
let clickStartTime = 0;
const LONG_CLICK_THRESHOLD = 200;

let currentCursorState = 'default';

function setupMouseControls() {
  const canvas = renderer.domElement;
  let lastDragX = 0;
  let lastDragY = 0;

  canvas.addEventListener('mousedown', (e) => {
    resetIdleTimer();
    if (e.button === 0) {
      isLeftButtonDown = true;
      clickStartTime = Date.now();
      isLeftDragging = false;
      lastDragX = e.screenX;
      lastDragY = e.screenY;
    } else if (e.button === 2) {
      rotateStartX = e.clientX;
      rotateStartY = e.clientY;
      isRotating = true;
    }
  });

  canvas.addEventListener('mousemove', (e) => {
    if (isLeftButtonDown) {
      resetIdleTimer();
      const deltaX = e.screenX - lastDragX;
      const deltaY = e.screenY - lastDragY;
      lastDragX = e.screenX;
      lastDragY = e.screenY;
 
      if (Math.abs(deltaX) > 0 || Math.abs(deltaY) > 0) {
        if (!isLeftDragging) {
          isLeftDragging = true;
          playAllCharactersAnimation('run'); // Play RUN animation on all active characters!
        }
        if (window.electronAPI && window.electronAPI.moveWindow) {
          window.electronAPI.moveWindow(e.screenX, e.screenY, deltaX, deltaY);
        }
      }
      updateCursor('grabbing');
    } else if (isRotating && petWrapper) {
      const deltaX = (e.clientX - rotateStartX) * 0.008;
      petWrapper.rotation.y += deltaX;
      rotateStartX = e.clientX;
      rotateStartY = e.clientY;
    } else {
      const hit = getIntersectedObject(e.clientX, e.clientY);
      updateCursor(hit ? 'pointer' : 'default');
      
      const mouseX = (e.clientX / window.innerWidth) * 2 - 1;
      const mouseY = -(e.clientY / window.innerHeight) * 2 + 1;
      targetMousePos.set(mouseX * 2, mouseY * 2 + 0.6, 3);
    }
  });
 
  canvas.addEventListener('mouseup', (e) => {
    if (e.button === 0) {
      isLeftButtonDown = false;
      const clickDuration = Date.now() - clickStartTime;
      if (!isLeftDragging && clickDuration < LONG_CLICK_THRESHOLD) {
        const hit = getIntersectedObject(e.clientX, e.clientY);
        
        // Check if we clicked on our pet/character!
        let clickedCharacter = null;
        if (hit) {
          clickedCharacter = activeCharacters.find(char => {
            let isChild = false;
            char.mesh.traverse(child => {
              if (child === hit.object) isChild = true;
            });
            return isChild;
          });
        }

        if (clickedCharacter) {
          resetIdleTimer();
          
          if (clickedCharacter.state === 'sleep') {
            clickedCharacter.state = 'idle';
            playCharacterAnimation(clickedCharacter, 'hit', 0.1);
            
            if (particleManager) {
              particleManager.triggerEffect('spark', clickedCharacter.mesh.position);
            }
            
            const startledMsgs = [
              "أوه! لقد أفزعتني! 😲 كنت أحلم بقطع لحم ضخمة... 🍖💤",
              "من؟! ماذا؟! أنا مستيقظ تماماً ونشيط! لا داعي للقلق! 🫡🛡️",
              "ياه! من يجرؤ على إيقاظ الفارس العظيم أثناء قيلولته؟! 🪓😴",
              "أهلاً! كنت أريح عيني فقط ولم أكن نائماً أبداً! 😅⚔️"
            ];
            const randomMsg = startledMsgs[Math.floor(Math.random() * startledMsgs.length)];
            showBubble(randomMsg, false, 'topic');
            
            setTimeout(() => {
              if (clickedCharacter.state === 'idle') {
                playCharacterAnimation(clickedCharacter, 'idle', 0.4);
              }
            }, 2500);
          } else {
            playCharacterAnimation(clickedCharacter, 'interact', 0.2);
            
            const interactMsgs = [
              "أهلاً بك يا صديقي! كيف يمكنني مساعدتك اليوم؟ 👋🛡️",
              "درعي قوي جداً ولكنني أشعر بالدغدغة! لا تفعل ذلك! 😂🛡️",
              `${clickedCharacter.name.split(' ')[0]} في الخدمة! طاب يومك، واصل عملك الرائع! ☀️💻`,
              "هل ترغب في تغيير البطل؟ انقر على أيقونة الـ 👤 بالأعلى!",
              "أنا مستعد دائماً لحمايتك ودعمك في أي مهمة! ⚔️🤝"
            ];
            const randomMsg = interactMsgs[Math.floor(Math.random() * interactMsgs.length)];
            showBubble(randomMsg, false, 'topic');
            
            setTimeout(() => {
              if (clickedCharacter.state === 'idle') {
                playCharacterAnimation(clickedCharacter, 'idle', 0.4);
              }
            }, 2500);
          }
          return;
        }

        if (topicGenerator) {
          if (topicGenerator.isBusy()) {
            showBubble('Give me a moment, I am thinking... 🤔', false, 'topic');
            return;
          }
          // Play WALK animation on all active characters while thinking!
          playAllCharactersAnimation('walk');
          showBubble('Let me think about that... 🤔', false, 'topic');
          const topicTimeout = setTimeout(() => {
            showBubble('Connection issue. Let me try again... 🌊', true, 'topic');
            playAllCharactersAnimation('idle'); // Return all to idle
          }, 20000);
          topicGenerator.generateTopic().then(topic => {
            clearTimeout(topicTimeout);
            playAllCharactersAnimation('idle'); // Return all to idle
            if (topic) {
              showBubble(topic, false, 'topic');
            } else {
              const currentBubble = document.getElementById('bubble-text');
              if (currentBubble && currentBubble.textContent.includes('Connection issue')) {
                return;
              }
              showBubble('Connection issue. Let me try again... 🌊', true, 'topic');
            }
          });
        }
      }
      if (isLeftDragging) {
        playAllCharactersAnimation('idle'); // Return all to idle
      }
      isLeftDragging = false;
    } else if (e.button === 2) {
      isRotating = false;
    }
  });

  canvas.addEventListener('mouseleave', () => {
    isLeftButtonDown = false;
    isLeftDragging = false;
    isRotating = false;
  });

  canvas.addEventListener('contextmenu', (e) => {
    e.preventDefault();
    toggleRadialMenu(e.clientX, e.clientY);
  });

  canvas.addEventListener('mousedown', () => {
    hideRadialMenu();
  });
}

// Radial Menu Logic
function toggleRadialMenu(x, y) {
  const menu = document.getElementById('radial-menu');
  if (!menu) return;

  if (!menu.classList.contains('hidden')) {
    hideRadialMenu();
    return;
  }

  // Position at click
  menu.style.left = x + 'px';
  menu.style.top = y + 'px';
  menu.classList.remove('hidden');

  // Position buttons in a circle
  const buttons = menu.querySelectorAll('.radial-btn');
  const radius = 50; // Distance from center
  const total = buttons.length;

  buttons.forEach((btn, index) => {
    const angle = (index / total) * Math.PI * 2 - Math.PI / 2; // Start from top
    const btnX = Math.cos(angle) * radius;
    const btnY = Math.sin(angle) * radius;
    btn.style.transform = `translate(calc(-50% + ${btnX}px), calc(-50% + ${btnY}px))`;

    btn.onclick = (e) => {
      e.stopPropagation();
      const action = btn.getAttribute('data-action');
      if (action) handleMenuAction(action);
      hideRadialMenu();
    };
  });
}

function hideRadialMenu() {
  const menu = document.getElementById('radial-menu');
  if (menu) menu.classList.add('hidden');
}

// Hologram Popup Logic
function showHologram(title, contentHtml) {
  const popup = document.getElementById('hologram-popup');
  const titleEl = popup.querySelector('.hologram-title');
  const contentEl = popup.querySelector('.hologram-content');

  if (popup && titleEl && contentEl) {
    titleEl.textContent = title;
    contentEl.innerHTML = contentHtml;
    popup.classList.remove('hidden');
  }
}

function hideHologram() {
  const popup = document.getElementById('hologram-popup');
  if (popup) popup.classList.add('hidden');
}

// Setup hologram close button
document.addEventListener('DOMContentLoaded', () => {
  const closeBtn = document.querySelector('.hologram-close');
  if (closeBtn) {
    closeBtn.addEventListener('click', hideHologram);
  }
});

let isListening = false;
let recognition = null;

function initSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    showBubble('Sorry, voice is not supported in this browser.', true);
    return;
  }
  recognition = new SpeechRecognition();
  recognition.lang = 'ar-SA'; // Arabic by default for Rafiq
  recognition.continuous = false;
  recognition.interimResults = false;

  recognition.onstart = () => {
    isListening = true;
    showBubble('Listening... 🎙️', true);
    // highlight mic button if open
    const micBtn = document.getElementById('setting-mic-btn');
    if (micBtn) micBtn.innerHTML = '🛑 Stop Listening';
  };

  recognition.onresult = async (event) => {
    const transcript = event.results[0][0].transcript;
    showBubble(`You said: "${transcript}"`, true);
    
    // Send to OpenClaw via backend!
    if (window.electronAPI?.sendToOpenClaw) {
        showBubble('Thinking...', true);
        try {
           const res = await window.electronAPI.sendToOpenClaw(transcript, 'agent:main:openai-user:desktop-pet:chat');
           if (res && res.success) {
               showBubble(res.reply, true, 'ai_agent');
               // Basic TTS
               const utterance = new SpeechSynthesisUtterance(res.reply);
               utterance.lang = 'ar-SA';
               window.speechSynthesis.speak(utterance);
           } else {
               showBubble('Oops, I had an error.', true);
           }
        } catch (err) {
            showBubble('Connection error.', true);
        }
    }
  };

  recognition.onerror = (event) => {
    showBubble('Voice error: ' + event.error, true);
    isListening = false;
  };

  recognition.onend = () => {
    isListening = false;
    const micBtn = document.getElementById('setting-mic-btn');
    if (micBtn) micBtn.innerHTML = '🎙️ Start Listening (Mic)';
  };
}

function toggleVoice() {
  if (!recognition) initSpeechRecognition();
  if (isListening) {
    recognition.stop();
  } else {
    recognition.start();
  }
}

async function handleMenuAction(action) {
  switch (action) {
    case 'mic':
      toggleVoice();
      break;
    case 'settings':
      const settingsHtml = `
        <div style="display: flex; flex-direction: column; gap: 15px; padding: 10px;">
          <button id="setting-start-backend" style="background: #10b981; color: white; border: none; padding: 10px; border-radius: 8px; cursor: pointer; font-size: 14px; font-weight: bold;">
            🚀 Start Rafiq Backend
          </button>
          <button id="setting-mic-btn" style="background: #6366f1; color: white; border: none; padding: 10px; border-radius: 8px; cursor: pointer; font-size: 14px; font-weight: bold;">
            🎙️ Start Listening (Mic)
          </button>
          <div id="settings-status" style="font-size: 12px; color: #94a3b8; text-align: center;">Checking status...</div>
        </div>
      `;
      showHologram('Rafiq Settings', settingsHtml);

      // Attach event listeners after rendering
      setTimeout(async () => {
        const startBtn = document.getElementById('setting-start-backend');
        const micBtn = document.getElementById('setting-mic-btn');
        const statusDiv = document.getElementById('settings-status');

        if (isListening && micBtn) micBtn.innerHTML = '🛑 Stop Listening';

        micBtn.onclick = () => toggleVoice();

        startBtn.onclick = async () => {
          startBtn.innerHTML = 'Starting... ⏳';
          startBtn.disabled = true;
          if (window.electronAPI?.startRafiqBackend) {
            const res = await window.electronAPI.startRafiqBackend();
            statusDiv.innerHTML = res.success ? '✅ Backend started!' : '❌ Error: ' + res.error;
          }
          startBtn.innerHTML = '🚀 Start Rafiq Backend';
          startBtn.disabled = false;
        };

        // Check current status
        if (window.electronAPI?.checkRafiqBackendStatus) {
            const res = await window.electronAPI.checkRafiqBackendStatus();
            if (res.running) {
                statusDiv.innerHTML = '✅ Backend is currently RUNNING';
                startBtn.style.background = '#64748b'; // greyed out
            } else {
                statusDiv.innerHTML = '⚠️ Backend is STOPPED';
            }
        }
      }, 100);
      break;
    case 'focus':
      showBubble('Focus mode activated 🎯', true);
      break;
    case 'hide':
      if (window.electronAPI?.hideWindow) window.electronAPI.hideWindow();
      break;
  }
}

document.addEventListener('click', () => {
  hideRadialMenu();
});

function connectWebSocket() {
  if (websocket) { try { websocket.close(); } catch (e) { } }
  const PYTHON_PORT = 8765;
  let reconnectAttempts = 0;
  const MAX_RECONNECT_ATTEMPTS = 100; // Increased to handle slow server starts
  const RECONNECT_DELAY = 3000;
  function tryConnect() {
    if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
      console.log('⚠️ WebSocket reconnect attempts exceeded, stopping.');
      simulateSystemStatus();
      return;
    }
    reconnectAttempts++;
    console.log(`🔌 Attempting to connect to Python WebSocket (ws://127.0.0.1:${PYTHON_PORT}) - Attempt ${reconnectAttempts}`);
    try {
      websocket = new WebSocket(`ws://127.0.0.1:${PYTHON_PORT}`);
      websocket.onopen = () => {
        console.log('✅ Python WebSocket connected successfully');
        reconnectAttempts = 0;
      };
      websocket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === 'topic_response') showBubble(data.message || data.text, true);
          else if (data.type === 'system_status') handleSystemStatus(data);
          else if (data.type === 'tool.call') handleToolCall(data);
          else if (data.type === 'hologram') showHologram(data.title || 'Rafiq AI', data.content || data.message);
          else if (data.type === 'crack_screen' || data.type === 'task_complete') { window.triggerScreenKnock(); }
          else if (data.type === 'action') executeSpecificAction(data.action);
          else if (data.type === 'bubble') showBubble(data.message, data.autoHide !== false, 'ai_agent');
        } catch (e) { }
      };
      websocket.onclose = () => {
        console.log('⚠️ Python WebSocket connection closed');
        if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
          console.log(`⏳ Reconnecting in ${RECONNECT_DELAY / 1000}s...`);
          setTimeout(tryConnect, RECONNECT_DELAY);
        }
      };
      websocket.onerror = (error) => {
        console.error('❌ Python WebSocket error:', error);
      };
    } catch (e) {
      console.error('❌ WebSocket connection failed:', e);
      if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) setTimeout(tryConnect, RECONNECT_DELAY);
    }
  }
  tryConnect();
}

let systemStatusMonitorEnabled = false;

function handleToolCall(event) {
  const { tool, summary, action } = event;
  showBubble(summary, false);
  if (toolActionInterval) { clearInterval(toolActionInterval); isActionInProgress = false; }
  if (currentToolEffect) { currentToolEffect.dispose(); currentToolEffect = null; }
  if (action && !isActionInProgress) {
    executeSpecificAction(action);
    toolActionInterval = setInterval(() => {
      if (!isActionInProgress) executeSpecificAction(action);
    }, 3000);
  }
  if (tool === 'exec' && typeof CodeRainParticle !== 'undefined') {
    currentToolEffect = new CodeRainParticle(scene);
  }
  currentToolState = { tool, action };
  if (systemStatusMonitorEnabled) systemStatusMonitorEnabled = false;
}

function handleSystemStatus(data) {
  const { cpu, memory, gpu, performance_score, performance_level } = data;
  if (colorRenderer && performance_level) {
    colorRenderer.updateColor(performance_level);
  }
  if (systemStatusMonitorEnabled && currentBubbleSource === 'status') {
    const bubble = document.getElementById('speech-bubble');
    const text = document.getElementById('bubble-text');
    if (bubble && text && !bubble.classList.contains('hidden')) {
      const statusText = `💻 CPU: ${cpu.toFixed(0)}% | RAM: ${memory.toFixed(0)}% | ${performance_level}`;
      text.textContent = statusText;
    }
  }
}

function executeSpecificAction(actionName) {
  if (!pet || isActionInProgress) return;
  isActionInProgress = true;
  triggerActionEffects(actionName, petWrapper ? petWrapper.position : pet.position);
  switch (actionName) {
    case 'wiggle':
      let wiggleProgress = 0;
      const wiggleInterval = setInterval(() => {
        wiggleProgress += 0.1;
        if (wiggleProgress <= Math.PI * 4) {
          const rotation = Math.sin(wiggleProgress) * 0.4;
          if (petWrapper) petWrapper.rotation.z = rotation; else pet.rotation.z = rotation;
        } else {
          clearInterval(wiggleInterval);
          if (petWrapper) petWrapper.rotation.z = 0; else pet.rotation.z = 0;
          isActionInProgress = false;
        }
      }, 16);
      break;
    case 'bounce':
      let bounceCount = 0;
      const bounceInterval = setInterval(() => {
        bounceCount++;
        if (bounceCount <= 7) {
          const jumpHeight = 0.6 * Math.pow(0.7, bounceCount);
          let jumpProgress = 0;
          const jumpInterval = setInterval(() => {
            jumpProgress += 0.1;
            if (jumpProgress <= Math.PI) {
              if (petWrapper) petWrapper.position.y = Math.sin(jumpProgress) * jumpHeight;
              else pet.position.y = Math.sin(jumpProgress) * jumpHeight;
            } else { clearInterval(jumpInterval); }
          }, 16);
        } else {
          clearInterval(bounceInterval);
          if (petWrapper) petWrapper.position.y = 0; else pet.position.y = 0;
          isActionInProgress = false;
        }
      }, 400);
      break;
    case 'shake':
      let shakeCount = 0;
      const shakeInterval = setInterval(() => {
        shakeCount++;
        if (shakeCount <= 20) {
          const offset = (Math.random() - 0.5) * 0.3;
          if (petWrapper) { petWrapper.position.x = offset; petWrapper.rotation.y += (Math.random() - 0.5) * 0.2; }
          else { pet.position.x = offset; pet.rotation.y += (Math.random() - 0.5) * 0.2; }
        } else {
          clearInterval(shakeInterval);
          if (petWrapper) { petWrapper.position.x = 0; petWrapper.rotation.y = 0; }
          else { pet.position.x = 0; pet.rotation.y = 0; }
          isActionInProgress = false;
        }
      }, 30);
      break;
    case 'stretch':
      let stretchProgress = 0;
      const initialScale = pet.scale.x;
      const stretchInterval = setInterval(() => {
        stretchProgress += 0.12;
        if (stretchProgress <= Math.PI * 2) {
          const stretch = Math.sin(stretchProgress) * 0.15;
          const scaleY = initialScale * (1 - stretch);
          const scaleXZ = initialScale * (1 + stretch * 0.6);
          if (petWrapper) petWrapper.scale.set(scaleXZ, scaleY, scaleXZ);
          else pet.scale.set(scaleXZ, scaleY, scaleXZ);
        } else {
          clearInterval(stretchInterval);
          if (petWrapper) petWrapper.scale.set(initialScale, initialScale, initialScale);
          else pet.scale.set(initialScale, initialScale, initialScale);
          isActionInProgress = false;
        }
      }, 16);
      break;
    case 'spiral':
      let spiralProgress = 0;
      const direction = Math.random() > 0.5 ? 1 : -1;
      const spiralInterval = setInterval(() => {
        spiralProgress += 0.06;
        if (spiralProgress <= Math.PI * 6) {
          const radius = 0.8;
          const x = Math.cos(spiralProgress * direction) * radius;
          const z = Math.sin(spiralProgress * direction) * radius;
          const y = spiralProgress * 0.12;
          if (petWrapper) { petWrapper.position.set(x, y, z); petWrapper.rotation.y = -spiralProgress * direction; }
          else { pet.position.set(x, y, z); pet.rotation.y = -spiralProgress * direction; }
        } else {
          clearInterval(spiralInterval);
          if (petWrapper) { petWrapper.position.set(0, 0, 0); petWrapper.rotation.y = 0; }
          else { pet.position.set(0, 0, 0); pet.rotation.y = 0; }
          isActionInProgress = false;
        }
      }, 16);
      break;
    case 'jump':
      let jumpProgress = 0;
      const jumpInterval = setInterval(() => {
        jumpProgress += 0.05;
        if (jumpProgress <= Math.PI) {
          if (petWrapper) petWrapper.position.y = Math.sin(jumpProgress) * 0.5;
          else pet.position.y = Math.sin(jumpProgress) * 0.5;
        } else {
          clearInterval(jumpInterval);
          if (petWrapper) petWrapper.position.y = 0; else pet.position.y = 0;
          isActionInProgress = false;
        }
      }, 16);
      break;
    case 'nod':
      let nodCount = 0;
      const nodInterval = setInterval(() => {
        nodCount++;
        if (nodCount <= 6) {
          if (petWrapper) petWrapper.rotation.x = 0.3; else pet.rotation.x = 0.3;
          setTimeout(() => {
            if (petWrapper) petWrapper.rotation.x = -0.2; else pet.rotation.x = -0.2;
          }, 150);
        } else {
          clearInterval(nodInterval);
          if (petWrapper) petWrapper.rotation.x = 0; else pet.rotation.x = 0;
          isActionInProgress = false;
        }
      }, 300);
      break;
    case 'pulse':
      let pulseCount = 0;
      const pulseInterval = setInterval(() => {
        pulseCount++;
        if (pulseCount <= 10) {
          const scale = 1 + Math.sin(pulseCount * 0.5) * 0.15;
          if (petWrapper) petWrapper.scale.set(scale, scale, scale);
          else pet.scale.set(scale, scale, scale);
        } else {
          clearInterval(pulseInterval);
          if (petWrapper) petWrapper.scale.set(1, 1, 1); else pet.scale.set(1, 1, 1);
          isActionInProgress = false;
        }
      }, 150);
      break;
  }
}

function simulateSystemStatus() {
  const levels = ['Idle', 'Busy', 'Stressed', 'Max Load'];
  setInterval(() => {
    const level = levels[Math.floor(Math.random() * levels.length)];
    if (colorRenderer) colorRenderer.updateColor(level);
  }, 5000);
}

function hideLoading() {
  const loading = document.getElementById('loading');
  if (loading) loading.style.display = 'none';
}

let bubbleHideTimer = null;
let currentBubbleSource = null;

function showBubble(message, autoHide = true, source = 'default') {
  const bubble = document.getElementById('speech-bubble');
  const text = document.getElementById('bubble-text');
  if (bubble && text) {
    currentBubbleSource = source;
    if (bubbleHideTimer) { clearTimeout(bubbleHideTimer); bubbleHideTimer = null; }
    text.textContent = message;
    bubble.classList.remove('hidden');
    bubble.classList.add('visible');
    
    // Trigger pointing/waving animation
    activeCharacters.forEach(char => {
      if (char.state === 'idle') {
        playCharacterAnimation(char, 'interact', 0.2);
        char.state = 'interact';
        setTimeout(() => {
          if (char.state === 'interact') {
            char.state = 'idle';
            playCharacterAnimation(char, 'idle', 0.4);
          }
        }, 2500);
      }
    });

    // Always auto-hide after a short timeout (3s for normal, 4.5s for important/voice)
    const delay = autoHide ? 3000 : 4500;
    bubbleHideTimer = setTimeout(() => {
      bubble.classList.remove('visible');
      bubble.classList.add('hidden');
      currentBubbleSource = null;
      bubbleHideTimer = null;
    }, delay);
  }
}

let toolEventTimer = null;

function handleGatewayToolCall(toolData) {
  const { tool, phase, params, result, error } = toolData;
  window.electronAPI?.logToConsole?.('🔧 Gateway Tool Event', { tool, phase, params });
  if (toolEventTimer) clearTimeout(toolEventTimer);
  toolEventTimer = setTimeout(() => { processToolEvent(toolData); }, 80);
}

function processToolEvent(toolData) {
  const { tool, phase, params, result, error } = toolData;
  if (phase === 'start') {
    const config = getToolConfig(tool);
    showBubble(config.summary, false, 'tool');
    if (!isActionInProgress) { executeSpecificAction(config.action); isActionInProgress = true; }
    if (config.effect && particleManager) {
      if (currentToolEffect) currentToolEffect.dispose();
      if (config.effect === 'code-rain') currentToolEffect = new CodeRainParticle(scene);
      else if (config.effect === 'spark') particleManager.triggerEffect('spark', petWrapper.position);
    }
    if (colorRenderer) {
      colorRenderer.updateColor(config.color);
    }
    currentToolState = { tool, config };
  } else if (phase === 'result') {
    hideBubble();
    if (toolActionInterval) { clearInterval(toolActionInterval); toolActionInterval = null; isActionInProgress = false; }
    if (currentToolEffect) { if (currentToolEffect.dispose) currentToolEffect.dispose(); currentToolEffect = null; }
    if (colorRenderer) colorRenderer.updateColor('#B0C4DE');
    currentToolState = null;
  } else if (phase === 'error') {
    showBubble(`❌ ${tool} execution failed`, true, 'tool');
    window.electronAPI?.logToConsole?.('✅ Error bubble shown');
    if (colorRenderer) {
      colorRenderer.updateColor('#B0C4DE');
      window.electronAPI?.logToConsole?.('✅ Color reset to idle state');
    }
  }
}

async function init() {
  console.log('🚀 [init] Initializing...');
  try {
    scene = new THREE.Scene();
    const FIXED_WIDTH = 300;
    const FIXED_HEIGHT = 300;
    camera = new THREE.PerspectiveCamera(55, FIXED_WIDTH / FIXED_HEIGHT, 0.1, 1000);
    camera.position.set(0, 0.6, 5);

    renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setSize(FIXED_WIDTH, FIXED_HEIGHT);
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.style.background = 'transparent';
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.position = 'absolute';
    renderer.domElement.style.top = '0';
    renderer.domElement.style.left = '0';
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';

    const canvasContainer = document.getElementById('canvas-container');
    if (!canvasContainer) throw new Error('canvas-container not found');
    canvasContainer.appendChild(renderer.domElement);

    raycaster = new THREE.Raycaster();

    const ambientLight = new THREE.AmbientLight(0xffffff, 0.75);
    scene.add(ambientLight);
    const directionalLight = new THREE.DirectionalLight(0xffffff, 0.8);
    directionalLight.position.set(3, 5, 5);
    scene.add(directionalLight);
    const backLight = new THREE.DirectionalLight(0xffffff, 0.4);
    backLight.position.set(-3, 2, -3);
    scene.add(backLight);

    await loadGLBModel();
    await initModules();
    setupMouseControls();
    
    if (window.electronAPI && window.electronAPI.onGlobalMouseMove) {
      window.electronAPI.onGlobalMouseMove((data) => {
        const scale = 0.006;
        const maxDist = 3.5;
        const tx = Math.max(-maxDist, Math.min(maxDist, data.x * scale));
        const ty = Math.max(-maxDist, Math.min(maxDist, -data.y * scale + 0.6));
        targetMousePos.set(tx, ty, 3.0);
      });
    }

    setupCharacterSelectorUI();
    connectWebSocket();
    initGatewayConnection();

    animate();
    hideLoading();
    console.log('✅ [init] Complete');
  } catch (error) {
    console.error('❌ [init] Failed:', error);
  }
}

function setupCharacterSelectorUI() {
  const btn = document.getElementById('char-selector-btn');
  const dropdown = document.getElementById('char-dropdown');
  const checkbox = document.getElementById('squad-mode-checkbox');
  const house = document.getElementById('pet-house');
  
  if (house) {
    house.addEventListener('click', (e) => {
      e.stopPropagation();
      summonCompanionsFromHome();
      resetIdleTimer();
    });
  }
  
  if (!btn || !dropdown) return;
  
  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    dropdown.classList.toggle('show');
    resetIdleTimer();
  });
  
  dropdown.addEventListener('click', (e) => {
    e.stopPropagation(); // Prevent closing when clicking inside
  });
  
  document.addEventListener('click', () => {
    dropdown.classList.remove('show');
  });
  
  if (checkbox) {
    checkbox.addEventListener('change', (e) => {
      isSquadMode = e.target.checked;
      resetIdleTimer();
      
      // If we turned off Squad Mode, keep only the first active character
      if (!isSquadMode && activeCharacters.length > 1) {
        const keep = activeCharacters[0];
        while (activeCharacters.length > 1) {
          const char = activeCharacters.pop();
          petWrapper.remove(char.mesh);
        }
        rearrangeCharacters();
        updateActiveUIClasses();
      }
    });
  }
  
  const options = document.querySelectorAll('.char-option');
  options.forEach(opt => {
    opt.addEventListener('click', async () => {
      const charId = opt.getAttribute('data-char');
      if (charId) {
        resetIdleTimer();
        await toggleCharacter(charId);
      }
    });
  });

  setInterval(() => {
    if (isAtHome || isActionInProgress) return;
    
    const idleTime = Date.now() - lastInteractionTime;
    
    activeCharacters.forEach(char => {
      if (idleTime > IDLE_TIMEOUT_MS) {
        // Homing handled below
      } else {
        if (char.state !== 'idle') {
          char.state = 'idle';
          playCharacterAnimation(char, 'idle', 0.5);
        }
      }
    });

    if (idleTime > IDLE_TIMEOUT_MS) {
      sendCompanionsToHome();
    }
  }, 2000);
}

function updateActiveUIClasses() {
  const options = document.querySelectorAll('.char-option');
  options.forEach(opt => {
    const charId = opt.getAttribute('data-char');
    const isActive = activeCharacters.some(c => c.id === charId);
    if (isActive) {
      opt.classList.add('active');
    } else {
      opt.classList.remove('active');
    }
  });
}

function resetIdleTimer() {
  lastInteractionTime = Date.now();
  if (isAtHome) {
    summonCompanionsFromHome();
  }
}

function sendCompanionsToHome() {
  if (isAtHome) return;
  isAtHome = true;
  
  const selectorBtn = document.getElementById('char-selector-btn');
  if (selectorBtn) selectorBtn.classList.add('hidden');
  const dropdown = document.getElementById('char-dropdown');
  if (dropdown) dropdown.classList.remove('visible');
  
  showBubble("أنا هخش أنام دلوقتي في بيتي الصغير، لا تزعجني! ⛺💤", false, 'topic');
  
  activeCharacters.forEach(char => {
    char.state = 'sleep';
    playCharacterAnimation(char, 'sleep', 0.3);
  });
  
  setTimeout(() => {
    if (!isAtHome) return; // Prevent racing condition if user interacted during timeout
    
    let slideY = -0.8;
    const slideInterval = setInterval(() => {
      slideY -= 0.08;
      activeCharacters.forEach(char => {
        char.mesh.position.y = slideY;
      });
      
      if (slideY <= -2.5) {
        clearInterval(slideInterval);
        if (petWrapper) petWrapper.visible = false;
        
        // Hide speech bubble once pet is fully inside the house
        const bubble = document.getElementById('speech-bubble');
        if (bubble) {
          bubble.classList.remove('visible');
          bubble.classList.add('hidden');
        }
        
        const house = document.getElementById('pet-house');
        if (house) house.classList.add('visible');
      }
    }, 16);
  }, 1800);
}

function summonCompanionsFromHome() {
  if (!isAtHome) return;
  isAtHome = false;
  
  const selectorBtn = document.getElementById('char-selector-btn');
  if (selectorBtn) selectorBtn.classList.remove('hidden');
  
  const house = document.getElementById('pet-house');
  if (house) house.classList.remove('visible');
  
  if (petWrapper) {
    petWrapper.visible = true;
    activeCharacters.forEach(char => {
      char.mesh.position.y = -2.5;
      char.state = 'idle';
      playCharacterAnimation(char, 'idle', 0);
    });
    
    if (particleManager) {
      particleManager.triggerEffect('spark', petWrapper.position);
    }
  }
  
  let slideY = -2.5;
  const slideInterval = setInterval(() => {
    slideY += 0.08;
    activeCharacters.forEach(char => {
      char.mesh.position.y = Math.min(-0.8, slideY);
    });
    
    if (slideY >= -0.8) {
      clearInterval(slideInterval);
      activeCharacters.forEach(char => {
        char.mesh.userData.groundY = -0.8;
        // Play funny dizzy hit animation on wake up
        playCharacterAnimation(char, 'hit', 0.2);
        setTimeout(() => {
          if (char.state === 'idle' && !isAtHome) {
            playCharacterAnimation(char, 'idle', 0.4);
          }
        }, 2200);
      });
      
      const wakePhrases = [
        "صباح الخير! 🥱 دقيقة واحدة... أين درعي وسيفي؟ 🛡️😂",
        "يا إلهي! لقد أفزعتني! 😲 كنت أحلم بقطع لحم ضخمة... 🍖💤",
        "أهلاً! كنت أريح عيني فقط ولم أكن نائماً أبداً في البيت! 😅⚔️",
        "أنا مستيقظ! ⚔️ كنت فقط أختبر جودة وسائد البيت الصغير! 😂"
      ];
      showBubble(wakePhrases[Math.floor(Math.random() * wakePhrases.length)], false, 'topic');
    }
  }, 16);
}

let raycaster = null;
let mouse = new THREE.Vector2();
let clickHitModel = false;

function getIntersectedObject(clientX, clientY) {
  if (!camera || !scene || !raycaster) return null;
  const canvas = renderer.domElement;
  mouse.x = (clientX / canvas.clientWidth) * 2 - 1;
  mouse.y = -(clientY / canvas.clientHeight) * 2 + 1;
  raycaster.setFromCamera(mouse, camera);
  const intersects = raycaster.intersectObjects(scene.children, true);
  if (intersects.length > 0) {
    return intersects[0];
  }
  return null;
}

let disableAnimationUpdate = false;
const EFFECT_TYPES = ['star_trail', 'rotation_ring', 'trail', 'shockwave', 'expansion_ring', 'spark'];
const ACTION_EFFECT_MAP = {
  'wiggle': ['star_trail', 'expansion_ring'],
  'bounce': ['trail', 'shockwave', 'expansion_ring'],
  'shake': ['spark', 'expansion_ring', 'star_trail'],
  'stretch': ['expansion_ring', 'spark'],
  'spiral': ['star_trail', 'trail'],
  'jump': ['trail', 'shockwave', 'star_trail'],
};

function triggerActionEffects(actionType, petPosition) {
  if (!particleManager) return;
  const availableEffects = ACTION_EFFECT_MAP[actionType] || ['expansion_ring'];
  const effectIndex = Math.floor(Math.random() * availableEffects.length);
  const selectedEffect = availableEffects[effectIndex];
  const effectMapping = { 'star_trail': 'rotateCW', 'trail': 'jump', 'shockwave': 'jump', 'expansion_ring': 'pulse', 'spark': 'spark' };
  const mappedEffect = effectMapping[selectedEffect] || 'pulse';
  particleManager.triggerEffect(mappedEffect, petPosition);
}

const clock = new THREE.Clock();

function animate() {
  requestAnimationFrame(animate);
  const delta = clock.getDelta();
  const time = Date.now() * 0.001;
  frameCount++;

  activeCharacters.forEach(char => {
    if (char.mixer) {
      char.mixer.update(delta);
      
      // Crucial: Update bone world matrices immediately after mixer update
      // so head-tracking worldToLocal calculations use up-to-date animated rotations!
      char.mesh.updateMatrixWorld(true);
      
      if (frameCount % 120 === 0) {
        const activeAction = char.currentAction;
        const hipsBone = char.mesh.getObjectByName('hips');
        const hipsRot = hipsBone ? `[${hipsBone.rotation.x.toFixed(3)}, ${hipsBone.rotation.y.toFixed(3)}, ${hipsBone.rotation.z.toFixed(3)}]` : 'none';
        let hipsWorldPosStr = 'none';
        if (hipsBone) {
          const wPos = new THREE.Vector3();
          hipsBone.getWorldPosition(wPos);
          hipsWorldPosStr = `[${wPos.x.toFixed(3)}, ${wPos.y.toFixed(3)}, ${wPos.z.toFixed(3)}]`;
        }
        console.log(`[Mixer Debug] ${char.id} (state: ${char.state}): mixerTime=${char.mixer.time.toFixed(3)}, action=${activeAction ? activeAction.getClip().name : 'none'}, weight=${activeAction ? activeAction.getEffectiveWeight().toFixed(2) : 0}, enabled=${activeAction ? activeAction.enabled : false}, hipsRot=${hipsRot}, hipsWorldPos=${hipsWorldPosStr}`);
      }
    }
    
    // Smooth head-tracking rotation towards targetMousePos (Jitter-free!)
    if (char.headBone && (char.state === 'idle' || char.state === 'interact')) {
      const headWorldPos = new THREE.Vector3();
      char.headBone.getWorldPosition(headWorldPos);
      
      const worldDir = targetMousePos.clone().sub(headWorldPos).normalize();
      
      const parentWorldQuat = new THREE.Quaternion();
      char.headBone.parent.getWorldQuaternion(parentWorldQuat);
      const dir = worldDir.applyQuaternion(parentWorldQuat.invert());
      
      const yaw = Math.atan2(dir.x, dir.z);
      const pitch = Math.asin(dir.y);
      
      const maxYaw = Math.PI / 4;   // Max 45 degrees yaw
      const maxPitch = Math.PI / 6; // Max 30 degrees pitch
      
      const targetYaw = Math.max(-maxYaw, Math.min(maxYaw, yaw));
      const targetPitch = Math.max(-maxPitch, Math.min(maxPitch, pitch));
      
      char.headBone.rotation.y = THREE.MathUtils.lerp(char.headBone.rotation.y, targetYaw, 0.1);
      char.headBone.rotation.x = THREE.MathUtils.lerp(char.headBone.rotation.x, -targetPitch, 0.1);
    }
  });

  if (activeCharacters.length > 0) {
    if (!isActionInProgress) {
      const floatSpeed = colorRenderer?.currentLevel === 'Max Load' ? 2.5 : 1;
      const floatAmp = colorRenderer?.currentLevel === 'Max Load' ? 0.08 : 0.04;
      activeCharacters.forEach((char, i) => {
        const groundY = char.mesh.userData.groundY !== undefined ? char.mesh.userData.groundY : -0.8;
        // Offsetting each character slightly in breathing and floating so they aren't synchronized like robots!
        char.mesh.position.y = groundY + Math.sin(time * floatSpeed + i * 0.7) * (floatAmp * 0.2);
      });
    }
    const cameraFloatTime = Date.now() * 0.0005;
    const cameraFloatOffset = Math.sin(cameraFloatTime) * 0.2;
    camera.position.z = cameraBaseZ + cameraFloatOffset;
    if (!isActionInProgress) {
      const breathSpeed = colorRenderer?.currentLevel === 'Max Load' ? 2.0 : 1.2;
      const breathAmp = colorRenderer?.currentLevel === 'Max Load' ? 0.08 : 0.05;
      const breathY = Math.sin(time * breathSpeed) * breathAmp;
      const breathScale = 1 + Math.sin(time * breathSpeed) * 0.03;
      if (petWrapper) { 
        petWrapper.position.y = breathY; 
        petWrapper.scale.set(breathScale, breathScale, breathScale); 
      }
    }
    if (particleManager) particleManager.update(delta);
    if (ecosystem) ecosystem.update(time);
  }
  renderer.render(scene, camera);
}

window.setPetColor = function (colorHex, useFlatColor = true) {
  if (modelLoader && activeCharacters.length > 0) {
    activeCharacters.forEach(char => {
      modelLoader.setColor(char.mesh, colorHex, useFlatColor);
    });
  } else {
    console.warn('⚠️ No active characters to color');
  }
};

window.getPetColor = function () {
  if (modelLoader) return modelLoader.getCurrentColor();
  return null;
};

window.triggerScreenKnock = function() {
  // 1. If companions are at home, summon them back immediately!
  if (isAtHome) {
    summonCompanionsFromHome();
  }
  resetIdleTimer();

  // 2. Play the HIT/KNOCK animation on all active characters!
  playAllCharactersAnimation('hit');

  // 3. Trigger the screen crack overlay
  const crackOverlay = document.getElementById('screen-crack-overlay');
  const canvasContainer = document.getElementById('canvas-container');
  
  if (crackOverlay) {
    crackOverlay.classList.remove('hidden');
    crackOverlay.classList.add('cracked');
  }

  // 4. Trigger physical canvas shake
  if (canvasContainer) {
    canvasContainer.classList.add('shake');
  }

  // 5. Show proud bubble message
  showBubble("Boom! Task completed successfully! 🏆⚔️", false, 'topic');

  // 6. After 4 seconds, auto-heal and reset
  setTimeout(() => {
    if (crackOverlay) {
      crackOverlay.classList.remove('cracked');
      setTimeout(() => {
        crackOverlay.classList.add('hidden');
      }, 300);
    }
    if (canvasContainer) {
      canvasContainer.classList.remove('shake');
    }
    playAllCharactersAnimation('idle');
  }, 4000);
};

// Global IPC Listeners for Sleep / Wake animations
if (window.electronAPI) {
  window.electronAPI.onGoToSleep?.(() => {
    console.log('Received go-to-sleep IPC');
    playAllCharactersAnimation('sleep');
    // Wait 3.5 seconds to play the sleep animation, then actually hide the window
    setTimeout(() => {
      window.electronAPI.hideWindow?.();
    }, 3500);
  });

  window.electronAPI.onWakeUp?.(() => {
    console.log('Received wake-up IPC');
    playAllCharactersAnimation('idle');
  });
}

init();