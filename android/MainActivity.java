package cn.course.approval;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.text.InputType;
import android.webkit.*;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;
import android.widget.Toolbar;
import java.util.ArrayList;

public class MainActivity extends Activity {
    private WebView web;
    private String server;
    private Uri photo;
    private ValueCallback<Uri[]> callback;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        Toolbar bar = new Toolbar(this);
        bar.setTitle("企业审批");
        bar.getMenu().add("服务器").setShowAsAction(2);
        bar.setOnMenuItemClickListener(item -> { configure(); return true; });
        layout.addView(bar, -1, -2);
        web = new WebView(this);
        layout.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(layout);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (local(u)) return false;
                if ("https".equals(u.getScheme()) || "http".equals(u.getScheme())) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, u)); }
                    catch (ActivityNotFoundException e) { message("手机未安装浏览器"); }
                }
                return true;
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError error) {
                if (r.isForMainFrame()) message("连接失败，请检查服务器地址和网络");
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> result,
                                                       FileChooserParams params) {
                finishPick(null);
                callback = result;
                new AlertDialog.Builder(MainActivity.this)
                    .setItems(new String[]{"拍摄照片", "选择图片或 PDF"}, (d, i) -> choose(i == 0))
                    .setOnCancelListener(d -> finishPick(null)).show();
                return true;
            }
        });
        web.setDownloadListener((url, agent, disposition, mime, size) -> {
            Uri u = Uri.parse(url);
            if (!local(u)) return;
            String name = URLUtil.guessFileName(url, disposition, mime);
            DownloadManager.Request req = new DownloadManager.Request(u)
                .setTitle(name).setMimeType(mime)
                .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name)
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null) req.addRequestHeader("Cookie", cookie);
            getSystemService(DownloadManager.class).enqueue(req);
            message("正在下载附件");
        });
        server = getPreferences(0).getString("server", "");
        if (server.isEmpty()) configure(); else web.loadUrl(server + "/");
    }

    private boolean local(Uri uri) {
        return server.equals(uri.getScheme() + "://" + uri.getAuthority());
    }

    private void message(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    private void configure() {
        EditText address = new EditText(this);
        address.setSingleLine();
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setHint("http://192.168.1.10:18730");
        address.setText(server);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("审批服务器地址")
            .setView(address).setNegativeButton("取消", null).setPositiveButton("连接", null).show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String value = address.getText().toString().trim();
            Uri uri = Uri.parse(value.contains("://") ? value : "http://" + value);
            if (uri.getHost() == null || uri.getUserInfo() != null ||
                    !("http".equals(uri.getScheme()) || "https".equals(uri.getScheme()))) {
                address.setError("请填写有效的 HTTP 或 HTTPS 地址");
                return;
            }
            server = uri.getScheme() + "://" + uri.getAuthority();
            getPreferences(0).edit().putString("server", server).apply();
            web.loadUrl(server + "/");
            dialog.dismiss();
        });
    }

    private void choose(boolean camera) {
        try {
            if (camera) {
                ContentValues values = new ContentValues();
                values.put(MediaStore.Images.Media.DISPLAY_NAME, "receipt-" + System.currentTimeMillis() + ".jpg");
                values.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                photo = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
                if (photo == null) throw new IllegalStateException();
                Intent capture = new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                    .putExtra(MediaStore.EXTRA_OUTPUT, photo)
                    .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivityForResult(capture, 1);
            } else {
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                    .putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"image/png","image/jpeg","application/pdf"});
                startActivityForResult(pick, 2);
            }
        } catch (RuntimeException e) {
            finishPick(null);
            message("无法打开相机或文件，请重新选择");
        }
    }

    private void finishPick(Uri[] result) {
        if (callback != null) callback.onReceiveValue(result);
        callback = null;
        if (photo != null && result == null) getContentResolver().delete(photo, null, null);
        photo = null;
    }

    @Override protected void onActivityResult(int code, int status, Intent data) {
        super.onActivityResult(code, status, data);
        if (status != RESULT_OK || callback == null) { finishPick(null); return; }
        if (code == 1 && photo != null) {
            finishPick(new Uri[]{photo});
        } else if (data != null && data.getClipData() != null) {
            ArrayList<Uri> files = new ArrayList<>();
            for (int i=0; i<data.getClipData().getItemCount(); i++) {
                Uri u = data.getClipData().getItemAt(i).getUri();
                if (u != null && "content".equals(u.getScheme())) files.add(u);
            }
            finishPick(files.toArray(new Uri[0]));
        } else {
            Uri u = data == null ? null : data.getData();
            finishPick(u != null && "content".equals(u.getScheme()) ? new Uri[]{u} : null);
        }
    }

    @Override public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else moveTaskToBack(true);
    }
}
