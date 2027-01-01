package com.viitube.proxy;

import com.viitube.proxy.proto.ProtoReader;
import com.viitube.proxy.proto.ProtoWriter;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/**
 * The native "Search filter" dialog of YouTube 14.38.53. A search answer carries the choices,
 * each with a token; Apply searches again and sends the tokens of the selected ones back.
 */
final class SearchFilters {
    private SearchFilters() { }

    // A token is "field:value": field 0 is the sort order, the others are YouTube's filter fields.
    private static final String[][] SPINNERS = {
            {"Sort by", "Relevance", "0:0", "Rating", "0:1", "Upload date", "0:2", "View count", "0:3"},
            {"Type", "All", "2:0", "Video", "2:1", "Channel", "2:2", "Playlist", "2:3", "Movie", "2:4"},
            {"Upload date", "Anytime", "1:0", "Last hour", "1:1", "Today", "1:2", "This week", "1:3",
                    "This month", "1:4", "This year", "1:5"},
            {"Duration", "Any", "3:0", "Under 4 minutes", "3:1", "4 - 20 minutes", "3:3",
                    "Over 20 minutes", "3:2"}
    };
    private static final String[] FEATURES = {"Features", "Live", "8:1", "4K", "14:1", "HD", "4:1",
            "Subtitles/CC", "5:1", "Creative Commons", "6:1", "360\u00b0", "15:1", "VR180", "26:1",
            "3D", "7:1", "HDR", "25:1", "Location", "23:1", "Purchased", "9:1"};

    /** The selected tokens of a search request: request.filters (20) . token (1). */
    static List<String> selected(byte[] request) throws IOException {
        List<String> tokens = new ArrayList<String>();
        ProtoReader reader = new ProtoReader(request, 0, request.length);
        while (reader.hasMore()) {
            int tag = reader.readTag();
            if (tag != ((20 << 3) | 2)) {
                reader.skip(tag);
                continue;
            }
            ProtoReader filters = reader.readMessage();
            while (filters.hasMore()) {
                int inner = filters.readTag();
                if (inner == ((1 << 3) | 2)) tokens.add(filters.readString());
                else filters.skip(inner);
            }
        }
        return tokens;
    }

    /** YouTube's search parameters for the tokens, empty when nothing narrows the search. */
    static byte[] upstreamParams(List<String> tokens) {
        ProtoWriter filter = new ProtoWriter();
        int sort = 0;
        for (String[] group : groups()) {
            for (int i = 2; i < group.length; i += 2) {
                if (!tokens.contains(group[i])) continue;
                String[] token = group[i].split(":");
                int field = Integer.parseInt(token[0]);
                int value = Integer.parseInt(token[1]);
                if (field == 0) sort = value;
                else if (value != 0) filter.writeInt32(field, value);
            }
        }
        ProtoWriter params = new ProtoWriter();
        if (sort != 0) params.writeInt32(1, sort);
        byte[] filters = filter.toByteArray();
        if (filters.length > 0) params.writeBytes(2, filters);
        return params.toByteArray();
    }

    /** The search answer's filter menu (field 13), with the current selection marked. */
    static byte[] menu(List<String> tokens) {
        ProtoWriter list = new ProtoWriter();
        for (String[] group : groups()) {
            boolean chips = group == FEATURES;
            int chosen = 2;
            for (int i = 2; !chips && i < group.length; i += 2) {
                if (tokens.contains(group[i])) chosen = i;
            }
            ProtoWriter entry = new ProtoWriter();
            for (int i = 2; i < group.length; i += 2) {
                boolean selected = chips ? tokens.contains(group[i]) : i == chosen;
                ProtoWriter option = new ProtoWriter();
                option.writeBytes(1, text(group[i - 1]));
                option.writeInt32(2, selected ? 2 : 1);
                option.writeString(3, group[i]);
                entry.writeBytes(1, option.toByteArray());
            }
            if (chips) entry.writeBool(2, true);
            entry.writeBytes(3, text(group[0]));
            list.writeBytes(1, entry.toByteArray());
        }
        // sub menu (188186167) > renderer (1) > simpleSearchFilterGroupRenderer (187333422)
        return wrap(13, wrap(188186167, wrap(1, wrap(187333422, list.toByteArray()))));
    }

    private static List<String[]> groups() {
        List<String[]> groups = new ArrayList<String[]>();
        for (String[] spinner : SPINNERS) groups.add(spinner);
        groups.add(FEATURES);
        return groups;
    }

    private static byte[] text(String value) {
        ProtoWriter run = new ProtoWriter();
        run.writeString(1, value);
        return wrap(1, run.toByteArray());
    }

    private static byte[] wrap(int field, byte[] value) {
        ProtoWriter writer = new ProtoWriter();
        writer.writeBytes(field, value);
        return writer.toByteArray();
    }
}
