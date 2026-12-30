if(location.protocol==='https:'){
  const form=document.createElement('form')
  form.method='post'
  form.action='/ops/'
  form.innerHTML='<input type="hidden" name="csrfmiddlewaretoken"><input type="hidden" name="logout" value="1"><button class="ghost" type="submit">退出登录</button>'
  form.onsubmit=()=>{
    form.elements.csrfmiddlewaretoken.value=document.cookie.split('; ').find(c=>c.startsWith('__Host-sxcsrf='))?.split('=')[1]||''
  }
  document.querySelector('footer').append(form)
}
