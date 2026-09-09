const search=document.querySelector('#search'), status=document.querySelector('#status');
function filter(){let count=0;const q=search.value.toLocaleLowerCase();
 document.querySelectorAll('tbody tr').forEach(row=>{
 const show=row.textContent.toLocaleLowerCase().includes(q)&&
 (!status.value||row.dataset.status===status.value);
 row.hidden=!show;if(show)count++;});
 document.querySelector('#count').textContent=count+' notes shown';}
search.addEventListener('input',filter);status.addEventListener('change',filter);
document.querySelector('#print').addEventListener('click',()=>window.print());
