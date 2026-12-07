import test from 'node:test';
import assert from 'node:assert/strict';
import {samplePosition, addSample, heightText} from '../acculift/ui/touchscreen.mjs';

test('interpolates both motors continuously and independently',()=>{
  const history=[{at:0,a:0,b:0},{at:100,a:1,b:.8},{at:200,a:2,b:1.6}];
  assert.deepEqual(samplePosition(history,50),{a:.5,b:.4});
  const frames=Array.from({length:13},(_,i)=>samplePosition(history,i*16).a);
  for(let i=1;i<frames.length;i++)assert.ok(Math.abs(frames[i]-frames[i-1]-.16)<1e-8);
});
test('never predicts past the most recent acknowledged position',()=>{
  const history=[{at:0,a:99,b:98},{at:100,a:100,b:99}];
  assert.equal(samplePosition(history,10000).a,100);
  assert.equal(samplePosition(history,-1).a,99);
});
test('e-stop, fault, pause and manual changes can snap immediately',()=>{
  const history=[{at:0,a:0,b:0},{at:100,a:10,b:10}];
  const stopped=addSample(history,{at:110,a:8,b:7},true);
  assert.equal(stopped.length,1);
  assert.equal(samplePosition(stopped,-50).a,8);
});
test('resets after a connection gap and bounds retained history',()=>{
  let history=addSample([{at:0,a:0,b:0}],{at:2000,a:20,b:20});
  assert.equal(history.length,1);
  for(let i=1;i<100;i++)history=addSample(history,{at:2000+i*100,a:i,b:i});
  assert.ok(history.length<=21);
});
test('formats metric, decimal imperial and fractional imperial',()=>{
  assert.equal(heightText(12.7,true,false),'12.700');
  assert.equal(heightText(12.7,false,false),'0.5000');
  assert.equal(heightText(38.1,false,true),'1 1/2');
  assert.equal(heightText(-6.35,false,true),'−1/4');
  assert.equal(heightText(25.39,false,true),'1');
});
