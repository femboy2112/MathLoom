// Verify the actual model code embedded in the standalone demo.
// This is not a browser interaction, layout, or accessibility test.
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../ui/Mathloom_workbench_demo.html"),"utf8");
const js=html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(js); // syntax check full UI script
const source=js.slice(js.indexOf("const defaults="),js.indexOf("function makeControls"));
vm.runInNewContext(source+`
function check(ok, msg){if(!ok)throw Error(msg)}
check(model().result===4, 'line default');
state.m=2;check(model().result===5,'line parameter update');
example='quad';state={...defaults.quad};check(model().result===4,'quadratic default');
state.a=0;check(model().result===0,'quadratic zero');
example='collatz';state={...defaults.collatz};
let m=model();check(m.result===1n,'Collatz result');
check(m.trace.join(',')==='7,11,17,13,5,1','carry reconstruction');
check(m.props.find(p=>p.name==='Strict descent').cls==='no','descent witness');
state.w=4;check(model().result===5n,'cut window');
state.w=0;check(model().props.find(p=>p.name==='Strict descent').cls==='unknown','zero window unknown');
for(let n=1;n<=99;n+=2)for(let w=0;w<=12;w++){
 state={n,w};let x=BigInt(n);for(let i=0;i<w;i++){x=3n*x+1n;while(x%2n===0n)x/=2n}
 check(model().result===x, 'carry replay holdout');
}
console.log('UI template models: 9 targeted assertions and 650 direct-vs-replay comparisons passed.');
`,{console});
