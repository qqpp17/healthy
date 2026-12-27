<script>
import { useStore } from './utils/store.js';
import { hasSession, restoreSession } from './utils/auth.js';

export default {
  onLaunch: function(options) {
    console.log('App Launch - 福禄寿健康监测 (OneNET/weart)');
    const store = useStore();
    store.initApp();
    // 管理后台使用独立的管理员登录，不走普通用户登录拦截
    const launchPath = (options && options.path) || '';
    if (launchPath.indexOf('pages/admin/index') !== -1) return;
    const toLogin = () => uni.reLaunch({ url: '/pages/login/index' });
    if (!hasSession()) {
      setTimeout(toLogin, 0);
      return;
    }
    restoreSession().then((valid) => {
      if (!valid) toLogin();
    });
  },
  onShow: function() {
    console.log('App Show');
  },
  onHide: function() {
    console.log('App Hide');
  }
}
</script>

<style>
/*每个页面公共css */
page {
  background-color: #f3f4f4;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}
</style>
