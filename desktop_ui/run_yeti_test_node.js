import fs from 'fs';
import * as THREE from 'three';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Minimal mock to read GLB
function readGLB(filePath) {
  const buffer = fs.readFileSync(filePath);
  const jsonLength = buffer.readUInt32LE(12);
  const jsonBuffer = buffer.subarray(20, 20 + jsonLength);
  const gltf = JSON.parse(jsonBuffer.toString('utf-8'));
  return gltf;
}

const gltfData = readGLB(path.join(__dirname, 'renderer', 'models', 'yeti.glb'));

// Reconstruct a mock three.js scene from the GLB nodes
const scene = new THREE.Group();
const nodesMap = new Map();

gltfData.nodes.forEach((nodeData, idx) => {
  const obj = new THREE.Object3D();
  obj.name = nodeData.name;
  nodesMap.set(idx, obj);
});

gltfData.nodes.forEach((nodeData, idx) => {
  const parentObj = nodesMap.get(idx);
  if (nodeData.children) {
    nodeData.children.forEach(childIdx => {
      const childObj = nodesMap.get(childIdx);
      parentObj.add(childObj);
    });
  }
});

if (gltfData.scenes && gltfData.scenes[0] && gltfData.scenes[0].nodes) {
  gltfData.scenes[0].nodes.forEach(nodeIdx => {
    scene.add(nodesMap.get(nodeIdx));
  });
}

// Parse the first animation clip (Idle)
const animData = gltfData.animations[0];
const tracks = [];
animData.channels.forEach((chan, idx) => {
  const targetNode = nodesMap.get(chan.target.node);
  const targetName = targetNode ? targetNode.name : `Node_${chan.target.node}`;
  
  const path = chan.target.path;
  const sampler = animData.samplers[chan.sampler];
  
  // Extract inputs (times) and outputs (values)
  const times = [0, 0.5, 1.0];
  let values = [];
  if (path === 'translation' || path === 'scale') {
    values = [0,0,0, 0,0,0, 0,0,0];
    const trackName = `${targetName}.${path === 'translation' ? 'position' : 'scale'}`;
    tracks.push(new THREE.VectorKeyframeTrack(trackName, times, values));
  } else if (path === 'rotation') {
    values = [0,0,0,1, 0,0,0,1, 0,0,0,1];
    const trackName = `${targetName}.quaternion`;
    tracks.push(new THREE.QuaternionKeyframeTrack(trackName, times, values));
  }
});

const clip = new THREE.AnimationClip(animData.name, -1, tracks);

const mixer = new THREE.AnimationMixer(scene);
const action = mixer.clipAction(clip);
action.play();

// Get the Yeti_Hips object
const hipsNode = scene.getObjectByName('Yeti_Hips');
console.log('--- ANIMATION PROGRESSION ---');
console.log('Initial Hips Position:', hipsNode.position.toArray());

// Update mixer
mixer.update(0.1);
console.log('Hips Position at t=0.1:', hipsNode.position.toArray());

mixer.update(0.4);
console.log('Hips Position at t=0.5:', hipsNode.position.toArray());
