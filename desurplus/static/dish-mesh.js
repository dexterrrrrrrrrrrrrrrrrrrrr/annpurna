/* Procedural dish illustrations. No downloaded models or inferred ingredients. */
export const DISHES=[
 {id:'thali',label:'South Indian Thali',category:'South Indian Thali',detail:'Rice, sambar, vegetables & papad',tag:'Full meal',icon:'thali'},
 {id:'pulao',label:'Vegetable Pulao',category:'Biryani / Pulav',detail:'Seasoned rice, peas, carrots & raita',tag:'Rice dish',icon:'rice'},
 {id:'biryani',label:'Biryani',category:'Biryani / Pulav',detail:'Layered saffron rice & fried onions',tag:'Rice dish',icon:'rice'},
 {id:'chapati',label:'Dry Sabzi & Chapati',category:'Dry Sabzi & Chapati',detail:'Stacked chapatis & dry vegetables',tag:'Flatbread',icon:'bread'},
 {id:'sambar',label:'Rice & Sambar',category:'Rice & Sambar',detail:'Steamed rice & a bowl of sambar',tag:'Rice dish',icon:'bowl'},
 {id:'curd',label:'Curd Rice & Sides',category:'Curd Rice & Sides',detail:'Creamy rice, tempering & pickle',tag:'Chilled dish',icon:'bowl'},
 {id:'curry',label:'Non-Veg Curry & Rice',category:'Non-Veg Curry & Rice',detail:'Rice, curry pieces & gravy',tag:'Non-vegetarian',icon:'curry'}
];
export function buildDish(THREE,id='thali'){
 const spec=DISHES.find(d=>d.id===id||d.category===id||d.label===id)||DISHES[0],group=new THREE.Group();group.name='dish:'+spec.id;
 let seed=spec.id.split('').reduce((n,c)=>n+c.charCodeAt(0),41);const random=()=>{seed=(seed*16807)%2147483647;return(seed-1)/2147483646};
 const material=(color,props={})=>new THREE.MeshStandardMaterial({color,roughness:.75,...props}),steel=material(0xc1ccc7,{metalness:.93,roughness:.23}),herb=material(0x39712e),orange=material(0xd98225),green=material(0x66852c),cream=material(0xd9bb76),red=material(0x9d3321),white=material(0xf4edd7),foodMaterials=[];let grains=0;
 const add=(geo,mat,x,y,z)=>{const m=new THREE.Mesh(geo,mat);m.position.set(x,y,z);m.castShadow=true;m.receiveShadow=true;group.add(m);return m};
 const ball=(mat,x,y,z,r=.06)=>add(new THREE.SphereGeometry(r,8,5),mat,x,y,z);
 const leaf=(x,y,z,scale=1)=>{const m=ball(herb,x,y,z,.065);m.scale.set(scale*1.8,.18,scale*.7);m.rotation.y=random()*6.28};
 const bowl=(x,z,color,r=.8,depth=.45)=>{const points=[new THREE.Vector2(.04,0),new THREE.Vector2(r*.72,0),new THREE.Vector2(r*.84,.11),new THREE.Vector2(r,depth),new THREE.Vector2(r*.96,depth+.02),new THREE.Vector2(r*.79,.13),new THREE.Vector2(r*.7,.045),new THREE.Vector2(.04,.045)];add(new THREE.LatheGeometry(points,40),steel,x,.18,z);const rim=add(new THREE.TorusGeometry(r,.026,8,48),steel,x,.18+depth,z);rim.rotation.x=Math.PI/2;const liquid=new THREE.MeshPhysicalMaterial({color,roughness:.32,clearcoat:.65});foodMaterials.push(liquid);add(new THREE.CylinderGeometry(r*.9,r*.82,.04,40),liquid,x,.13+depth,z);return .16+depth};
 const garnish=(x,y,z,r=.65,n=20)=>{for(let i=0;i<n;i++){const a=random()*6.28,d=Math.sqrt(random())*r;leaf(x+Math.cos(a)*d,y,z+Math.sin(a)*d,.6)}};
 const rice=(x,z,r,colors,count=1200,curd=false)=>{const mat=material(0xffffff,{roughness:curd?.4:.82});foodMaterials.push(mat);const mesh=new THREE.InstancedMesh(new THREE.SphereGeometry(.075,6,4),mat,count),dummy=new THREE.Object3D();mesh.name='rice-grains';for(let i=0;i<count;i++){const a=random()*6.28,d=Math.sqrt(random())*r;dummy.position.set(x+Math.cos(a)*d,.23+Math.max(0,.75*(1-d*d/(r*r)))*random(),z+Math.sin(a)*d);dummy.rotation.set(random(),a,random());dummy.scale.set(1.2,.44,.48);dummy.updateMatrix();mesh.setMatrixAt(i,dummy.matrix);mesh.setColorAt(i,new THREE.Color(colors[Math.floor(random()*colors.length)]))}group.add(mesh);grains+=count;return mat};
 const vegetable=(x,y,z,i)=>{if(i%3===0)return ball(green,x,y,z,.065);const m=add(new THREE.BoxGeometry(.13,.12,.15),i%3===1?orange:cream,x,y,z);m.rotation.set(random()*.4,random()*6.28,random()*.3);return m};
 const vegetables=(x,y,z,r=.6,n=35)=>{for(let i=0;i<n;i++){const a=random()*6.28,d=Math.sqrt(random())*r;vegetable(x+Math.cos(a)*d,y+random()*.07,z+Math.sin(a)*d,i)}};
 const bread=(x,z,r=.8,papad=false)=>{const c=document.createElement('canvas');c.width=c.height=256;const ctx=c.getContext('2d');ctx.fillStyle=papad?'#dfcd83':'#ccaa70';ctx.fillRect(0,0,256,256);for(let i=0;i<600;i++){ctx.fillStyle=i%3?'#a77c45':'#78532e';ctx.globalAlpha=.1+random()*.5;ctx.beginPath();ctx.ellipse(random()*256,random()*256,1+random()*5,1+random()*3,random()*3,0,7);ctx.fill()}const texture=new THREE.CanvasTexture(c);texture.colorSpace=THREE.SRGBColorSpace;const mat=material(0xffffff,{map:texture,roughness:.86});foodMaterials.push(mat);for(let i=0;i<(papad?1:3);i++){const m=add(new THREE.CylinderGeometry(r,r,papad?.024:.045,48),mat,x+i*.035,.23+i*.065,z);m.rotation.y=i*.37}};
 const raita=(x,z)=>{const y=bowl(x,z,0xf1eee1,.69,.36);for(let i=0;i<20;i++){const a=random()*6.28,d=random()*.5;ball(i%2?green:orange,x+Math.cos(a)*d,y,z+Math.sin(a)*d,.025)}};
 const pickle=(x,z)=>{const y=bowl(x,z,0x974221,.4,.22);vegetables(x,y,z,.27,9)};
 if(spec.id==='chapati'){
  bread(-1.45,.15,1.03);const y=bowl(.9,-.65,0x849139,1.03,.4);vegetables(.9,y,-.65,.88,75);garnish(.9,y+.12,-.65,.8);pickle(.4,1.6);
 }else if(spec.id==='pulao'||spec.id==='biryani'){
  const biryani=spec.id==='biryani';rice(-.8,0,1.75,biryani?[0xfff0ba,0xdcae45,0xf7e8c3,0xe1b857]:[0xe4d39c,0xf0dfb0,0xd6c58d],1900);vegetables(-.8,.61,0,1.48,biryani?36:86);garnish(-.8,.83,0,1.2,35);raita(1.25,-1.4);pickle(1.5,1);
  if(biryani){const onion=material(0x895427);for(let i=0;i<25;i++){const m=add(new THREE.TorusGeometry(.1,.017,4,10,Math.PI*1.3),onion,-.8+(random()-.5)*2.1,.79,(random()-.5)*2.1);m.rotation.set(Math.PI/2,random(),random()*6.28)}}else{for(let i=0;i<10;i++){const cashew=add(new THREE.TorusGeometry(.08,.027,5,12,Math.PI*1.4),cream,-.8+(random()-.5)*2.1,.78,(random()-.5)*2.1);cashew.rotation.x=Math.PI/2}}
 }else if(spec.id==='curd'){
  const yogurt=material(0xf2f0e2,{roughness:.37});const mound=ball(yogurt,-1,.38,0,1.3);mound.scale.set(1.1,.27,1);rice(-1,0,1.42,[0xfffcf0,0xecebdc],1400,true);const mustard=material(0x3b3026),pomegranate=material(0xb93436);for(let i=0;i<60;i++){const a=random()*6.28,d=random()*1.15;ball(i%4===0?pomegranate:mustard,-1+Math.cos(a)*d,.75,Math.sin(a)*d,i%4===0?.035:.016)}garnish(-1,.79,0,1.05,15);pickle(1.4,-.8);bread(1.3,1.1,.65,true);
 }else if(spec.id==='curry'){
  rice(-1.5,.15,1.25,[0xfff7df,0xf4ecd4],1250);const y=bowl(.8,-.6,0xa74e20,1.03,.48),meat=material(0x99602e);for(let i=0;i<8;i++){const a=i*2.4,d=i%2?.5:.2,m=ball(meat,.8+Math.cos(a)*d,y+.06,-.6+Math.sin(a)*d,.18);m.scale.set(1.25,.7,.8)}const bone=add(new THREE.CylinderGeometry(.04,.04,.35,10),white,1.13,y+.1,-.35);bone.rotation.z=1.3;garnish(.8,y+.2,-.6,.8);pickle(.45,1.6);
 }else if(spec.id==='sambar'){
  rice(-1.6,0,1.35,[0xfff7df,0xf4ecd4],1400);const y=bowl(.9,-.2,0xb56c24,1.06,.5);vegetables(.9,y,-.2,.86,22);garnish(.9,y+.1,-.2,.8);bread(.3,1.8,.6,true);
 }else{
  rice(-1.6,.05,1.1,[0xfff7df,0xf4ecd4],1100);const y=bowl(.45,-1.65,0xc18b28);vegetables(.45,y,-1.65,.58,12);garnish(.45,y+.08,-1.65);const vy=bowl(1.15,.4,0x718d2b);vegetables(1.15,vy,.4,.64,36);bread(-.2,1.85,.75,true);raita(1.4,1.65);
 }
 const mould=[];for(let i=0;i<12;i++){const m=ball(herb,-1+Math.sin(i*3)*.8,.8,Math.cos(i*3)*.8,.035);m.visible=false;mould.push(m)}
 return {group,name:spec.label,id:spec.id,grains,setProgress(progress,danger,gas){for(const mat of foodMaterials){if(mat.map){mat.roughness=.86+progress*.14}else if(mat.isMeshPhysicalMaterial){mat.roughness=.32+progress*.6;mat.clearcoat=.65*(1-progress)}else mat.color.set(0xffffff).lerp(new THREE.Color(0x9a916c),progress*.5)}for(const m of mould)m.visible=progress>0&&(danger>210||gas>62)},dispose(){const geometries=new Set(),materials=new Set(),textures=new Set();group.traverse(o=>{if(o.isInstancedMesh)o.dispose();if(o.geometry)geometries.add(o.geometry);for(const m of o.material?Array.isArray(o.material)?o.material:[o.material]:[]){materials.add(m);if(m.map)textures.add(m.map)}});for(const g of geometries)g.dispose();for(const t of textures)t.dispose();for(const m of materials)m.dispose()}};
}
