import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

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

const yeti = readGLB(path.join(__dirname, 'renderer', 'models', 'yeti.glb'));

console.log('=== YETI MESHES & SKINS ===');
if (yeti.meshes) {
  yeti.meshes.forEach((mesh, i) => {
    console.log(`Mesh ${i}: ${mesh.name}`);
    if (mesh.primitives) {
      mesh.primitives.forEach((prim, j) => {
        console.log(`  Primitive ${j}: attributes =`, Object.keys(prim.attributes));
      });
    }
  });
}

if (yeti.skins) {
  yeti.skins.forEach((skin, i) => {
    console.log(`Skin ${i}: ${skin.name || 'Unnamed Skin'}`);
    console.log(`  Joints count: ${skin.joints.length}`);
    console.log(`  Skeleton root node index: ${skin.skeleton !== undefined ? skin.skeleton : 'None'}`);
  });
}

if (yeti.nodes) {
  console.log('\n=== YETI SKINNED NODES ===');
  yeti.nodes.forEach((node, i) => {
    if (node.skin !== undefined) {
      console.log(`Node ${i}: ${node.name || 'Unnamed'}, uses Skin ${node.skin}, mesh = ${node.mesh}`);
    }
  });
}
