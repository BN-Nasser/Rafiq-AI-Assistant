import fs from 'fs';
import * as THREE from 'three';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Mock browser globals so Three.js can run in Node without canvas
global.window = {};
global.document = {
  createElement: () => ({})
};

// Custom minimal GLB parser to extract glTF JSON
function readGLB(filePath) {
  const buffer = fs.readFileSync(filePath);
  const magic = buffer.readUInt32LE(0);
  if (magic !== 0x46546C67) {
    console.error('Not a valid GLTF/GLB file:', filePath);
    return;
  }
  const jsonLength = buffer.readUInt32LE(12);
  const jsonBuffer = buffer.subarray(20, 20 + jsonLength);
  const gltf = JSON.parse(jsonBuffer.toString('utf-8'));
  return gltf;
}

const gltfData = readGLB(path.join(__dirname, 'renderer', 'models', 'yeti.glb'));

// Reconstruct a mock three.js scene from the GLB nodes to check name resolution
const scene = new THREE.Group();
const nodesMap = new Map();

// First pass: create Object3Ds for each node
gltfData.nodes.forEach((nodeData, idx) => {
  const obj = new THREE.Object3D();
  obj.name = nodeData.name;
  nodesMap.set(idx, obj);
});

// Second pass: establish hierarchy
gltfData.nodes.forEach((nodeData, idx) => {
  const parentObj = nodesMap.get(idx);
  if (nodeData.children) {
    nodeData.children.forEach(childIdx => {
      const childObj = nodesMap.get(childIdx);
      parentObj.add(childObj);
    });
  }
});

// Add scenes root children to scene
if (gltfData.scenes && gltfData.scenes[0] && gltfData.scenes[0].nodes) {
  gltfData.scenes[0].nodes.forEach(nodeIdx => {
    scene.add(nodesMap.get(nodeIdx));
  });
}

console.log('Mock Scene Hierarchy built!');

// Parse the first animation clip
const animData = gltfData.animations[0];
console.log(`\nParsing animation: "${animData.name}"`);

// Let's parse tracks
const tracks = [];
animData.channels.forEach((chan, idx) => {
  const targetNode = nodesMap.get(chan.target.node);
  const targetName = targetNode ? targetNode.name : `Node_${chan.target.node}`;
  
  // Track name in Three.js format
  const trackName = `${targetName}.${chan.target.path === 'translation' ? 'position' : (chan.target.path === 'rotation' ? 'quaternion' : chan.target.path)}`;
  tracks.push(new THREE.VectorKeyframeTrack(trackName, [0], [0, 0, 0]));
});

const clip = new THREE.AnimationClip(animData.name, -1, tracks);
console.log(`Created THREE.AnimationClip with ${clip.tracks.length} tracks.`);

// Create mixer and clipAction
const mixer = new THREE.AnimationMixer(scene);
const action = mixer.clipAction(clip);
action.play();

console.log('\n--- BINDING VERIFICATION ---');
// Let's check which tracks are bound
let boundCount = 0;
let unboundCount = 0;

action._propertyBindings.forEach((binding, idx) => {
  const isBound = binding && binding.node;
  if (isBound) {
    boundCount++;
  } else {
    unboundCount++;
    console.log(`Unbound track ${idx}: name = ${clip.tracks[idx].name}`);
  }
});

console.log(`\nSummary: Bound tracks = ${boundCount}, Unbound tracks = ${unboundCount}`);
