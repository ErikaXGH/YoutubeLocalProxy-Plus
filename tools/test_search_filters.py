#!/usr/bin/env python3
"""Check the native search filter menu and the parameters its selections turn into."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / "app/src/main/java/com/viitube/proxy"

test = """
package com.viitube.proxy;
import com.viitube.proxy.proto.*;
import java.util.*;
class SearchFiltersCheck {
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    static List<ProtoReader> all(ProtoReader reader, int number) throws Exception {
        List<ProtoReader> found = new ArrayList<ProtoReader>();
        while (reader.hasMore()) {
            int tag = reader.readTag();
            if ((tag >>> 3) == number) found.add(reader.readMessage());
            else reader.skip(tag);
        }
        return found;
    }
    static String status(List<String> tokens, int group, int option) throws Exception {
        byte[] menu = SearchFilters.menu(tokens);
        ProtoReader list = new ProtoReader(menu, 0, menu.length);
        for (int field : new int[]{13, 188186167, 1, 187333422}) list = all(list, field).get(0);
        ProtoReader entry = all(all(list, 1).get(group), 1).get(option);
        int state = 0;
        String token = "";
        while (entry.hasMore()) {
            int tag = entry.readTag();
            if ((tag >>> 3) == 2) state = entry.readInt32();
            else if ((tag >>> 3) == 3) token = entry.readString();
            else entry.skip(tag);
        }
        return state + " " + token;
    }
    public static void main(String[] args) throws Exception {
        ProtoWriter chosen = new ProtoWriter();
        for (String token : new String[]{"0:3", "2:1", "1:0", "8:1", "14:1"}) chosen.writeString(1, token);
        ProtoWriter request = new ProtoWriter();
        request.writeString(2, "cats");
        request.writeBytes(20, chosen.toByteArray());
        List<String> tokens = SearchFilters.selected(request.toByteArray());
        check(tokens.size() == 5, "tokens of the request");
        check(Arrays.equals(SearchFilters.upstreamParams(tokens),
                new byte[]{8, 3, 18, 6, 16, 1, 64, 1, 112, 1}), "YouTube parameters");
        List<String> none = new ArrayList<String>();
        check(SearchFilters.upstreamParams(none).length == 0, "defaults do not filter");
        check(status(none, 0, 0).equals("2 0:0") && status(none, 4, 0).equals("1 8:1"), "defaults");
        check(status(tokens, 0, 0).equals("1 0:0") && status(tokens, 0, 3).equals("2 0:3")
                && status(tokens, 4, 0).equals("2 8:1") && status(tokens, 4, 2).equals("1 4:1"),
                "selection is kept");
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    directory = Path(temp)
    (directory / "SearchFiltersCheck.java").write_text(test)
    subprocess.run(["javac", "-encoding", "utf-8", "-d", str(directory),
                    str(src / "proto/ProtoReader.java"), str(src / "proto/ProtoWriter.java"),
                    str(src / "proto/ProtoMessage.java"), str(src / "SearchFilters.java"),
                    str(directory / "SearchFiltersCheck.java")], check=True)
    subprocess.run(["java", "-cp", str(directory), "com.viitube.proxy.SearchFiltersCheck"], check=True)
print("Search filter checks passed")
