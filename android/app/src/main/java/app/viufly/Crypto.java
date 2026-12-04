package app.viufly;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** Must stay compatible with pc/sync.py. */
final class Crypto {
    private static byte[] sha256(String s) throws GeneralSecurityException {
        return MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));
    }

    /** Slow on purpose, to make password guessing expensive. */
    static String deriveSecret(String email, String password) throws GeneralSecurityException {
        PBEKeySpec spec = new PBEKeySpec(password.toCharArray(),
                ("viufly:" + email).getBytes(StandardCharsets.UTF_8), 600_000, 256);
        byte[] raw = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        return Base64.getUrlEncoder().withoutPadding().encodeToString(raw);
    }

    static String roomId(String secret) throws GeneralSecurityException {
        StringBuilder hex = new StringBuilder();
        for (byte b : sha256("room:" + secret)) hex.append(String.format("%02x", b & 0xff));
        return hex.toString();
    }

    private static Cipher cipher(int mode, String secret, byte[] iv) throws GeneralSecurityException {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(mode, new SecretKeySpec(sha256("key:" + secret), "AES"), new GCMParameterSpec(128, iv));
        return c;
    }

    static String encrypt(String secret, String text) throws GeneralSecurityException {
        byte[] iv = new byte[12];
        new SecureRandom().nextBytes(iv);
        byte[] data = cipher(Cipher.ENCRYPT_MODE, secret, iv).doFinal(text.getBytes(StandardCharsets.UTF_8));
        byte[] out = Arrays.copyOf(iv, iv.length + data.length);
        System.arraycopy(data, 0, out, iv.length, data.length);
        return Base64.getEncoder().encodeToString(out);
    }

    static String decrypt(String secret, String payload) throws GeneralSecurityException {
        byte[] raw = Base64.getDecoder().decode(payload);
        if (raw.length < 28) throw new GeneralSecurityException("short message");
        byte[] plain = cipher(Cipher.DECRYPT_MODE, secret, Arrays.copyOf(raw, 12)).doFinal(raw, 12, raw.length - 12);
        return new String(plain, StandardCharsets.UTF_8);
    }
}
