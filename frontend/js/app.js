const el = id => document.getElementById(id);
let selected, data, offset=0, busy=false, sequence=0;
const seats = new Map();
const active = ['confirmed','held','waiting'];
const price = value => '₹'+value.toLocaleString('en-IN');
function select(seat) {
  selected=seat;
  el('notice').textContent='';
  render();
}
for (const letter of 'ABCDEFGHIJ') {
  const row=document.createElement('div');
  row.className='seats';
  const label=document.createElement('b');
  label.textContent=letter;
  row.replaceChildren(label);
  for(let i=1;i<=10;i++){
    const key=letter+i;
    const button=document.createElement('button');
    button.textContent=i;
    button.disabled=true;
    button.onclick=()=>select(key);
    row.append(button);
    seats.set(key,button);
  }
  el('map').append(row);
}
async function request(path,method='GET',payload,token) {
  const headers={'Content-Type':'application/json'};
  if(token)headers['Idempotency-Key']=token;
  const response=await fetch('/api/'+path,{method,headers,body:JSON.stringify(payload),cache:'no-store'});
  const result=await response.json();
  if(!response.ok)throw Object.assign(Error(result.detail || 'Request failed'),{status:response.status});
  return result;
}
function current() {
  return data?.bookings.find(b=>b.seat===selected && active.includes(b.state));
}
function countdown(){
  const booking=current();
  if(booking?.state!=='held')return;
  const left=Math.max(0,Math.ceil(booking.deadline-Date.now()/1000-offset));
  el('description').textContent='Reserved for you · '+Math.floor(left/60)+':'+String(left%60).padStart(2,'0')+' remaining';
  el('pay').disabled=busy||!left;
}
function render(){
  if(!data)return;
  let available=0;
  for(const [key,button] of seats){
    const seat=data.seats[key];
    if(seat.state==='available')available++;
    button.disabled=busy;
    button.className=seat.state;
    button.setAttribute('aria-label',key+' '+seat.state);
    button.setAttribute('aria-pressed',String(selected===key));
    button.title=key+' · '+price(seat.price)+' · '+seat.state;
  }
  el('available').textContent=available+' / 100 available';
  const seat=data.seats[selected];
  const mine=current();
  el('seat').textContent=selected||'—';
  el('price').textContent=seat?price(seat.price):'—';
  el('reserve').hidden=!!mine;
  el('reserve').disabled=busy||!seat;
  el('payment').hidden=mine?.state!=='held';
  el('cancel').hidden=!mine;
  el('cancel').disabled=busy;
  el('reserve').textContent=seat && seat.state!=='available'?'Join waitlist':'Hold seat';
  if(mine?.state==='confirmed'){
    el('description').textContent='Confirmed · Receipt '+mine.receipt.slice(0,10);
    el('cancel').textContent='Cancel & simulate refund';
  }else if(mine?.state==='waiting'){
    el('description').textContent='Waitlist position '+mine.position+'. A hold starts automatically when your turn arrives.';
    el('cancel').textContent='Leave waitlist';
  }else if(mine){
    el('cancel').textContent='Release seat';
    countdown();
  }else if(seat){
    el('description').textContent=seat.state==='available'?'Hold this seat for two minutes to check out.':'This seat is occupied. Join the queue for the next opening.';
  }
  el('empty').hidden=!!data.bookings.length;
  const history=el('history');
  history.replaceChildren();
  for(const b of data.bookings){
    const entry=document.createElement('button');
    entry.className='entry';
    entry.textContent=b.seat+' · '+price(b.price);
    const badge=document.createElement('span');
    badge.textContent=b.state+(b.position?' #'+b.position:'');
    entry.append(badge);
    entry.onclick=()=>select(b.seat);
    entry.disabled=busy;
    history.append(entry);
  }
}
async function refresh(){
  const id=++sequence;
  try{
    const snapshot=await request('event');
    if(id!==sequence)return;
    data=snapshot;
    offset=data.now-Date.now()/1000;
    render();
  }catch{el('available').textContent='Reconnecting…';}
}
async function run(fn){
  if(busy)return;
  busy=true;
  render();
  try{el('notice').textContent=await fn();}
  catch(error){el('notice').textContent=error.message;}
  finally{busy=false;await refresh();}
}
el('reserve').onclick=()=>run(async()=>{
  const result=await request('bookings','POST',{seat:selected,wait:data.seats[selected].state!=='available'},crypto.randomUUID());
  return result.state==='waiting'?'Joined the waitlist.':'Seat held.';
});
el('pay').onclick=()=>run(async()=>{
  const token=crypto.randomUUID();
  const payload={outcome:el('outcome').value};
  const path='bookings/'+current().id+'/pay';
  try{await request(path,'POST',payload,token);}
  catch(error){
    if(error.status!==504)throw error;
    await request(path,'POST',payload,token);
    return 'Retry recovered the original receipt. One payment recorded.';
  }
  return 'Booking confirmed.';
});
el('cancel').onclick=()=>{
  const booking=current();
  if(booking && confirm('Cancel your reservation for '+booking.seat+'?'))run(async()=>{
    const result=await request('bookings/'+booking.id,'DELETE');
    return result.state==='refunded'?'Simulated refund recorded.':'Reservation cancelled.';
  });
};
request('session').then(async()=>{
  await refresh();
  setInterval(()=>{if(!busy&&!document.hidden)refresh();},1500);
  setInterval(countdown,250);
}).catch(()=>el('available').textContent='Reload to reconnect');
