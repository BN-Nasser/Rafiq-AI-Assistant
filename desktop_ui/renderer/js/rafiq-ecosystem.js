export class RafiqEcosystem {
  constructor(scene, showBubbleFunc) {
    this.scene = scene;
    this.showBubble = showBubbleFunc;
    this.angerLevel = 0;
    this.wifeModel = null;
    this.kidsModels = [];
    this.nestModel = null;
    
    // Crack overlay DOM element
    this.crackOverlay = document.getElementById('screen-crack-overlay');
    
    this.wifeMixer = null;
    this.kidsMixers = [];
    this.lastTime = 0;
  }

  // Initialize models for the family
  async init(THREE, modelLoader) {
    this.modelLoader = modelLoader; // Save for later use

    // Nest placeholder (a brown cylinder/bowl)
    const nestGeo = new THREE.CylinderGeometry(1.5, 1, 0.5, 16);
    const nestMat = new THREE.MeshPhongMaterial({ color: 0x8b5a2b });
    this.nestModel = new THREE.Mesh(nestGeo, nestMat);
    this.nestModel.position.set(-2, -1, 0);
    this.nestModel.userData = { type: 'nest' };
    this.scene.add(this.nestModel);

    // Wife
    try {
      const wifeGltf = await modelLoader.load('models/flamingo.glb');
      this.wifeModel = modelLoader.setup(wifeGltf, {
        scale: 0.01,
        position: { x: -2, y: -0.5, z: 0 },
        color: null,
        useFlatColor: false
      });
      this.wifeModel.userData = { type: 'wife' };
      this.scene.add(this.wifeModel);

      if (wifeGltf.animations && wifeGltf.animations.length > 0) {
        this.wifeMixer = new THREE.AnimationMixer(this.wifeModel);
        const action = this.wifeMixer.clipAction(wifeGltf.animations[0]);
        action.play();
      }
    } catch(e) {
      console.log("Fallback to wife sphere");
      const wifeGeo = new THREE.SphereGeometry(0.5, 32, 32);
      const wifeMat = new THREE.MeshPhongMaterial({ color: 0xffb6c1 });
      this.wifeModel = new THREE.Mesh(wifeGeo, wifeMat);
      this.wifeModel.position.set(-2, -0.5, 0);
      this.wifeModel.userData = { type: 'wife' };
      this.scene.add(this.wifeModel);
    }

    // Kids
    for(let i=0; i<2; i++) {
      try {
        const kidGltf = await modelLoader.load('models/parrot.glb');
        const kid = modelLoader.setup(kidGltf, {
          scale: 0.015,
          position: { x: -2 + (i === 0 ? -0.3 : 0.3), y: -0.5, z: 0.2 },
          color: null,
          useFlatColor: false
        });
        kid.userData = { type: 'kid' };
        this.kidsModels.push(kid);
        this.scene.add(kid);

        if (kidGltf.animations && kidGltf.animations.length > 0) {
          const kidMixer = new THREE.AnimationMixer(kid);
          const action = kidMixer.clipAction(kidGltf.animations[0]);
          action.play();
          this.kidsMixers.push(kidMixer);
        }
      } catch(e) {
        console.log("Fallback to kid sphere");
        const kidGeo = new THREE.SphereGeometry(0.25, 16, 16);
        const kidMat = new THREE.MeshPhongMaterial({ color: 0xadd8e6 });
        const kid = new THREE.Mesh(kidGeo, kidMat);
        kid.position.set(-2 + (Math.random() * 0.8 - 0.4), -0.5, (Math.random() * 0.8 - 0.4));
        kid.userData = { type: 'kid' };
        this.kidsModels.push(kid);
        this.scene.add(kid);
      }
    }
    
    console.log("🦅 Rafiq Family Ecosystem initialized.");
  }

  handleInteract(object) {
    const type = object.userData.type;
    switch(type) {
      case 'wife':
        this.angerLevel++;
        this.reactToWifeClick();
        break;
      case 'kid':
        this.angerLevel += 2;
        this.reactToKidClick(object.uuid);
        break;
      case 'nest':
        this.showBubble("Welcome to my nest. Don't touch my family.", true, 'family');
        break;
    }
  }

  reactToWifeClick() {
    // Wife physical reaction
    if (this.wifeModel) {
      this.wifeModel.userData.hitTime = Date.now();
      // Flash red if it's a fallback mesh
      if (this.wifeModel.isMesh) {
        this.wifeModel.material.color.setHex(0xff0000);
      }
    }

    if (this.angerLevel === 1) {
      this.showBubble("What are you looking at? Leave my wife alone.", true, 'family');
    } else if (this.angerLevel === 2) {
      this.showBubble("I said, stop bothering her! Focus on your work, Mohamed!", true, 'family');
    } else if (this.angerLevel >= 3) {
      this.triggerScreenCrack();
      this.angerLevel = 0; // reset
    }
  }

  reactToKidClick(kidId) {
    // Kid physical reaction
    const kid = this.kidsModels.find(k => k.uuid === kidId);
    if (kid) {
      kid.userData.hitTime = Date.now();
      kid.userData.velocity = { x: (Math.random() - 0.5) * 0.2, y: 0.2, z: -0.2 }; // knocked back
      if (kid.isMesh) {
        kid.material.color.setHex(0xff0000);
      }
    }

    if (this.angerLevel < 3) {
      this.showBubble("Don't touch my kids!!!", true, 'family');
      this.angerLevel = 3;
    } else {
      this.triggerScreenCrack();
      this.angerLevel = 0;
    }
  }

  triggerScreenCrack() {
    this.showBubble("THAT'S IT! 💥", true, 'family');
    
    // Play crack sound if we had audio context
    if (this.crackOverlay) {
      this.crackOverlay.classList.remove('hidden');
      this.crackOverlay.classList.add('cracked');
      
      // Auto-heal the screen after 5 seconds
      setTimeout(() => {
        this.crackOverlay.classList.remove('cracked');
        setTimeout(() => {
          this.crackOverlay.classList.add('hidden');
        }, 300); // transition time
      }, 5000);
    }
  }
  
  // Animation loop hook for family movement
  update(time) {
    const now = Date.now();
    const delta = this.lastTime ? (time - this.lastTime) : 0.016;
    this.lastTime = time;

    if (this.wifeMixer) this.wifeMixer.update(delta);
    this.kidsMixers.forEach(mixer => mixer.update(delta));

    if (this.wifeModel) {
      // Check hit reaction
      if (this.wifeModel.userData.hitTime && (now - this.wifeModel.userData.hitTime) < 500) {
         // Shaking and shrinking effect
         this.wifeModel.position.x = -2 + (Math.random() - 0.5) * 0.2;
         this.wifeModel.scale.set(0.8, 0.8, 0.8);
      } else {
         // Return to normal
         this.wifeModel.scale.set(1, 1, 1);
         this.wifeModel.position.x = -2;
          if (this.wifeModel.isMesh) {
            this.wifeModel.material.color.setHex(0xffb6c1); // Original color
          }
         // Simple wife idle animation
         this.wifeModel.position.y = -0.5 + Math.sin(time * 2) * 0.05;
      }
    }
    
    // Kids jumping or reacting to hit
    this.kidsModels.forEach((kid, idx) => {
      if (kid.userData.hitTime && (now - kid.userData.hitTime) < 1000) {
         // Knockback physics
         kid.position.x += kid.userData.velocity.x;
         kid.position.y += kid.userData.velocity.y;
         kid.position.z += kid.userData.velocity.z;
         kid.userData.velocity.y -= 0.01; // Gravity
         kid.rotation.x += 0.2; // Spinning
         kid.rotation.y += 0.2;
      } else {
         // Return to normal
          if (kid.isMesh) {
            kid.material.color.setHex(0xadd8e6);
          }
         kid.rotation.set(0, 0, 0);
         // Slowly move back to original spot if knocked away
         const targetX = -2 + (idx === 0 ? -0.3 : 0.3);
         const targetZ = 0.2;
         kid.position.x += (targetX - kid.position.x) * 0.05;
         kid.position.z += (targetZ - kid.position.z) * 0.05;
         // Normal jump
         kid.position.y = -0.5 + Math.abs(Math.sin(time * 5 + idx)) * 0.2;
      }
    });
  }
}
