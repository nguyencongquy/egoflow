import * as THREE from "../vendor/three/three.module.js";

// Schematic vehicle in the ego frame (+X forward). Never enters box picking or exports.
export function egoVehicle() {
  const group = new THREE.Group();
  group.matrixAutoUpdate = false;
  group.visible = false;
  function part(geometry, color, x, y, z, lit = false) {
    const material = lit ? new THREE.MeshLambertMaterial({color}) : new THREE.MeshBasicMaterial({color});
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(x,y,z);
    group.add(mesh);
    return mesh;
  }
  function shell(profile, width, color) {
    const shape = new THREE.Shape(profile.map(([x,z]) => new THREE.Vector2(x,z)));
    const geometry = new THREE.ExtrudeGeometry(shape, {
      depth:width, bevelThickness:0.055, bevelSize:0.055, bevelSegments:2,
    });
    part(geometry,color,0,width/2,0,true).rotation.x = Math.PI/2;
  }
  shell([[-0.9,0.33],[3.45,0.33],[3.39,0.75],[2.9,0.92],[-0.85,1]],1.76,0x16bfb9);
  shell([[-0.77,1],[-0.45,1.5],[1.73,1.5],[2.53,0.95]],1.58,0x163646);
  part(new THREE.BoxGeometry(2.28,1.64,0.09),0x9ef4ee,0.62,0,1.57);
  for (const side of [-1,1]) {
    for (const x of [0,2.64]) {
      part(new THREE.CylinderGeometry(0.34,0.34,0.24,20),0x0b151e,x,side*0.85,0.34);
      part(new THREE.CylinderGeometry(0.18,0.18,0.26,16),0x90a3b3,x,side*0.85,0.34);
    }
    part(new THREE.BoxGeometry(0.1,0.5,0.15),0xfff9ce,3.43,side*0.59,0.7);
    part(new THREE.BoxGeometry(0.1,0.42,0.15),0xff5261,-0.93,side*0.63,0.76);
    part(new THREE.BoxGeometry(0.1,0.08,0.54),0x25cdc4,0.75,side*0.84,1.25);
  }
  part(new THREE.BoxGeometry(1.28,0.13,0.08),0x48ffe0,4.29,0,0.45);
  part(new THREE.ConeGeometry(0.42,0.88,4),0x48ffe0,5.34,0,0.45).rotation.z = -Math.PI/2;
  const light = new THREE.DirectionalLight(0xffffff,2);
  light.position.set(4,6,8);
  group.add(light,new THREE.AmbientLight(0xffffff,1.5));
  const sensor = part(new THREE.CylinderGeometry(0.2,0.2,0.22,16),0x126583,0,0,0);
  sensor.rotation.x = Math.PI/2;
  group.setCalibration = (transform, translation) => {
    group.matrix.copy(transform);
    group.matrixWorldNeedsUpdate = true;
    sensor.position.fromArray(translation);
  };
  group.dispose = () => {
    for (const child of group.children) {
      child.geometry?.dispose();
      child.material?.dispose();
    }
  };
  return group;
}
