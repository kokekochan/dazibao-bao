// The native host sends only the selected quote. Navigation is an allowlist
// of actions, so lesson content has no general-purpose Java interface.
function showLesson(state) {
  function action(path) { location.href = '/action/'+path }
  return Lesson.render({...state,
    step:n=>action(n<0?'previous':'next'),
    copy:()=>action('copy'),
    copyPassage:q=>action('passage/'+q.id),
    language:code=>action('lang/'+code),
    book:()=>action('book'),
    audio:async id=>{
      const response=await fetch('/audio/'+id+'.m4a')
      if (!response.ok) throw Error(id)
      return response.blob()
    }
  },state.openDaily ? {view:'daily'} : undefined)
}
