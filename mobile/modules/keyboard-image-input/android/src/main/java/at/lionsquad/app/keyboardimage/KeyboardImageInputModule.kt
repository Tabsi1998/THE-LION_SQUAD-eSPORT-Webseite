package at.lionsquad.app.keyboardimage

import android.content.ContentResolver
import android.content.Context
import android.net.Uri
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.webkit.MimeTypeMap
import android.widget.EditText
import androidx.core.os.bundleOf
import androidx.core.view.OnReceiveContentListener
import androidx.core.view.ViewCompat
import expo.modules.kotlin.Promise
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import java.util.UUID
import java.util.concurrent.ExecutorService
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

// Bilder aus der Tastatur (#239): Samsung-Tastatur und Gboard reichen Sticker und GIFs per
// InputConnection.commitContent. Das TextInput von React Native nennt der Tastatur keine Bildtypen, deshalb
// lehnt Android sie ab. Das Modul gibt dem fertigen Eingabefeld einen OnReceiveContentListener -
// AppCompatEditText (ReactEditText) trägt die Typen dann in die EditorInfo ein -, kopiert das Bild in den
// App-Cache und meldet es als onKeyboardImage an JS. Geht das nicht (falscher Typ, zu groß, Lesefehler),
// kommt onKeyboardImageRejected - das Bild landet nie als content://-Text im Feld. Text geht den normalen Weg.
class KeyboardImageInputModule : Module() {
  // Kopiert wird nicht auf dem UI-Thread: bis zu 25 MB aus dem ContentProvider einer Tastatur ließen die
  // App sonst ruckeln oder einfrieren.
  private val copier: ExecutorService = Executors.newSingleThreadExecutor()

  override fun definition() = ModuleDefinition {
    Name("KeyboardImageInput")

    Events(EVENT, EVENT_REJECTED)

    OnCreate {
      appContext.reactContext?.let { context -> copier.execute { removeOldImages(context) } }
    }

    OnDestroy {
      copier.shutdown()
    }

    AsyncFunction("attach") { viewTag: Int, promise: Promise ->
      val view = appContext.findView<View>(viewTag)
      if (view !is EditText) {
        promise.resolve(null)
        return@AsyncFunction
      }
      ViewCompat.setOnReceiveContentListener(view, MIME_TYPES, listenerFor(viewTag))
      // Ist das Feld schon offen, kennt die Tastatur die neuen Typen erst nach einem Neustart der Eingabe.
      restartInput(view)
      promise.resolve(null)
    }.runOnQueue(Queues.MAIN)

    AsyncFunction("detach") { viewTag: Int, promise: Promise ->
      val view = appContext.findView<View>(viewTag)
      if (view is EditText) {
        ViewCompat.setOnReceiveContentListener(view, null, null)
        restartInput(view)
      }
      promise.resolve(null)
    }.runOnQueue(Queues.MAIN)
  }

  // Bild-Elemente (content:// mit Bildtyp) übernimmt das Modul ganz; alles andere - Text, andere Adressen -
  // geht zurück an das Eingabefeld und wird dort wie bisher behandelt.
  // Entschieden wird auf dem UI-Thread nur nach Schema und dem Typ, den die Tastatur in der ClipDescription
  // mitgibt - ohne getType, das ein IPC-Aufruf an ihren ContentProvider ist. Den echten Typ prüft copyImage
  // im Hintergrund.
  private fun listenerFor(viewTag: Int) = OnReceiveContentListener { view, payload ->
    val context = view.context.applicationContext
    val offersImage = payload.clip.description.hasMimeType("image/*")
    val split = payload.partition { item -> offersImage && item.uri?.scheme == ContentResolver.SCHEME_CONTENT }
    split.first?.let { images ->
      val clip = images.clip
      val uris = (0 until clip.itemCount).mapNotNull { index -> clip.getItemAt(index).uri }
      val copy = Runnable {
        for (uri in uris) {
          val image = copyImage(context, uri)
          if (image != null) sendEvent(EVENT, image.toBundle(viewTag))
          else sendEvent(EVENT_REJECTED, bundleOf("viewTag" to viewTag))
        }
      }
      // Nach OnDestroy (etwa Neuladen im Dev-Build) nimmt der Executor nichts mehr an; dann nicht abstürzen.
      try {
        copier.execute(copy)
      } catch (error: RejectedExecutionException) {
        // Das Bild geht verloren - JS hört ohnehin nicht mehr zu.
      }
    }
    split.second
  }

  private fun imageType(context: Context, uri: Uri): String? {
    // Nur Inhalte, die die Tastatur über ihren ContentProvider freigibt - kein file://, das sonst
    // mit den Rechten der App gelesen würde.
    if (uri.scheme != ContentResolver.SCHEME_CONTENT) return null
    val mimeType = try {
      context.contentResolver.getType(uri)?.lowercase()
    } catch (error: Exception) {
      null
    }
    return mimeType?.takeIf { it.startsWith("image/") }
  }

  private fun copyImage(context: Context, uri: Uri): KeyboardImage? {
    val resolver = context.contentResolver
    val mimeType = imageType(context, uri) ?: return null
    if (mimeType !in MIME_TYPES) return null
    val extension = MimeTypeMap.getSingleton().getExtensionFromMimeType(mimeType) ?: mimeType.substringAfter('/')
    val folder = File(context.cacheDir, FOLDER).apply { mkdirs() }
    val target = File(folder, "tastatur-${UUID.randomUUID()}.$extension")
    return try {
      var copied = 0L
      resolver.openInputStream(uri)?.use { input ->
        target.outputStream().use { output ->
          val buffer = ByteArray(64 * 1024)
          while (true) {
            val read = input.read(buffer)
            if (read < 0) break
            copied += read
            // Wie der Server (MAX_CHAT_IMAGE_UPLOAD_MB): größere Bilder gar nicht erst kopieren.
            if (copied > MAX_BYTES) throw TooLargeException()
            output.write(buffer, 0, read)
          }
        }
      } ?: return null
      if (copied == 0L) {
        target.delete()
        null
      } else {
        KeyboardImage(Uri.fromFile(target).toString(), mimeType, target.name, copied)
      }
    } catch (error: Exception) {
      target.delete()
      null
    }
  }

  // Hochgeladene Bilder braucht die App nicht mehr; was älter als ein Tag ist, räumt sie beim Start weg.
  private fun removeOldImages(context: Context) {
    val cutoff = System.currentTimeMillis() - TimeUnit.DAYS.toMillis(1)
    File(context.cacheDir, FOLDER).listFiles()?.filter { it.lastModified() < cutoff }?.forEach { it.delete() }
  }

  private fun restartInput(view: View) {
    val manager = view.context.getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager
    if (view.hasFocus()) manager?.restartInput(view)
  }

  private class TooLargeException : Exception()

  private data class KeyboardImage(val uri: String, val mimeType: String, val fileName: String, val fileSize: Long) {
    fun toBundle(viewTag: Int) = bundleOf(
      "viewTag" to viewTag,
      "uri" to uri,
      "mimeType" to mimeType,
      "fileName" to fileName,
      "fileSize" to fileSize.toDouble(),
    )
  }

  companion object {
    private const val EVENT = "onKeyboardImage"
    private const val EVENT_REJECTED = "onKeyboardImageRejected"
    private const val FOLDER = "keyboard-images"
    private const val MAX_BYTES = 25L * 1024 * 1024
    private val MIME_TYPES = arrayOf("image/gif", "image/png", "image/jpeg", "image/webp")
  }
}
