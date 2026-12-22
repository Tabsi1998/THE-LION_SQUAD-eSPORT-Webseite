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

// Bilder aus der Tastatur (#239): Samsung-Tastatur und Gboard reichen Sticker und GIFs per
// InputConnection.commitContent. Das TextInput von React Native nennt der Tastatur keine Bildtypen, deshalb
// lehnt Android sie ab. Das Modul gibt dem fertigen Eingabefeld einen OnReceiveContentListener -
// AppCompatEditText (ReactEditText) trägt die Typen dann in die EditorInfo ein -, kopiert das Bild in den
// App-Cache und meldet es als onKeyboardImage an JS. Text und alles, was nicht kopiert werden kann, geht
// den normalen Weg weiter.
class KeyboardImageInputModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("KeyboardImageInput")

    Events(EVENT)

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

  // Nur Elemente, die als Bild kopiert und an JS gemeldet wurden, nimmt das Modul heraus. Alles andere -
  // falscher Typ, zu groß, kein content://, eingefügter Text oder Adressen aus der Zwischenablage - geht
  // zurück an das Eingabefeld und wird dort wie bisher behandelt, statt still zu verschwinden.
  private fun listenerFor(viewTag: Int) = OnReceiveContentListener { view, payload ->
    val split = payload.partition { item ->
      val image = item.uri?.let { uri -> copyImage(view.context, uri) }
      if (image != null) sendEvent(EVENT, image.toBundle(viewTag))
      image != null
    }
    split.second
  }

  private fun copyImage(context: Context, uri: Uri): KeyboardImage? {
    // Nur Inhalte, die die Tastatur über ihren ContentProvider freigibt - kein file://, das sonst
    // mit den Rechten der App gelesen würde.
    if (uri.scheme != ContentResolver.SCHEME_CONTENT) return null
    val resolver = context.contentResolver
    val mimeType = resolver.getType(uri)?.lowercase() ?: return null
    if (mimeType !in MIME_TYPES) return null
    val extension = MimeTypeMap.getSingleton().getExtensionFromMimeType(mimeType) ?: mimeType.substringAfter('/')
    val folder = File(context.cacheDir, "keyboard-images").apply { mkdirs() }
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
    private const val MAX_BYTES = 25L * 1024 * 1024
    private val MIME_TYPES = arrayOf("image/gif", "image/png", "image/jpeg", "image/webp")
  }
}
