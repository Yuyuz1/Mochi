// Optional build-time adapter for Google's standalone Maven apksig library.
// The standard Android SDK build uses the bundled apksigner CLI instead.
import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.io.FileInputStream;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.Collections;

public final class SignApk {
    public static void main(String[] args) throws Exception {
        char[] password = System.getenv("MOCHI_TEST_PASS").toCharArray();
        KeyStore store = KeyStore.getInstance("PKCS12");
        try (FileInputStream in = new FileInputStream(args[0])) {
            store.load(in, password);
        }
        X509Certificate certificate = (X509Certificate) store.getCertificate("mochi-test");
        ApkSigner.SignerConfig signer = new ApkSigner.SignerConfig.Builder(
            "mochi-test", (PrivateKey) store.getKey("mochi-test", password),
            Collections.singletonList(certificate)).build();
        File apk = new File(args[2]);
        new ApkSigner.Builder(Collections.singletonList(signer))
            .setInputApk(new File(args[1])).setOutputApk(apk)
            .setMinSdkVersion(28).setV1SigningEnabled(false).setV2SigningEnabled(true)
            .setV3SigningEnabled(true).setV4SigningEnabled(false).build().sign();
        // Include an Android 7 verifier as well. Android 9+ will prefer v3 and skip v2.
        ApkVerifier.Result result = new ApkVerifier.Builder(apk)
            .setMinCheckedPlatformVersion(24).build().verify();
        if (!result.isVerified() || !result.isVerifiedUsingV2Scheme()
                || !result.isVerifiedUsingV3Scheme()
                || !result.getSignerCertificates().contains(certificate)) {
            throw new IllegalStateException("APK verification failed: " + result.getErrors());
        }
        System.out.println("APK v2 and v3 signatures verified.");
    }
}
