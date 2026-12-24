class ChatExtractor:
    MESSAGE_SELECT = """
        SELECT 
            m._id AS message_id,
            m.key_id,
            m.chat_row_id AS chat_id,
            m.timestamp,
            m.from_me,
            m.message_type,
            m.text_data AS message,

            CASE
                WHEN m.from_me = 1
                    THEN 'Me'
                
                WHEN NULLIF(sender.raw_string, '') IS NOT NULL
                    THEN sender.raw_string
                
                WHEN m.from_me = 0
                    AND chat_jid.server IN (
                    's.whatsapp.net', 'lid', 'c.us')
                    THEN COALESCE(
                        chat_jid.raw_string,
                        'Unknown'
                    )

                ELSE 'Unknown'

            END AS sender,

            media.mime_type,
            media.media_caption,
            quoted.text_data AS quoted_message

        FROM message m

        LEFT JOIN chat c
            ON m.chat_row_id = c._id

        LEFT JOIN jid chat_jid
            ON c.jid_row_id = chat_jid._id

        LEFT JOIN jid sender
            ON m.sender_jid_row_id = sender._id

        LEFT JOIN message_media media
            ON m._id = media.message_row_id

        LEFT JOIN message_quoted quoted
            ON m._id = quoted.message_row_id
"""
    def __init__(self, database_manager):
        self.db = database_manager

    def get_all_chats(self):

        query = """
            WITH message_counts AS(
                SELECT 
                    chat_row_id,
                    COUNT(*) AS total_messages
                FROM message
                GROUP BY chat_row_id
            )

            SELECT
                c._id AS chat_id,
                j.raw_string AS chat_jid,

                COALESCE(
                    NULLIF(c.subject, ''),
                    NULLIF(j.raw_string, ''),
                    'Chat_' || c._id
                ) AS chat_name,

                CASE
                    WHEN j.server = 'g.us'
                        THEN 'Group'

                    WHEN j.server IN (
                        's.whatsapp.net', 'lid', 'c.us'
                    )
                        THEN 'Individual'

                    WHEN j.server = 'broadcast'
                        THEN 'Broadcast'
                    
                    WHEN J.server = 'newsletter'
                        THEN 'Channel'

                    ELSE 'Other'
                END AS chat_type,

                c.archived,
                c.hidden,

                COALESCE(
                    mc.total_messages, 0
                ) AS total_messages

            FROM chat c

            LEFT JOIN jid j
                ON c.jid_row_id = j._id

            LEFT JOIN message_counts mc
                ON mc.chat_row_id = c._id
            
            WHERE COALESCE(mc.total_messages, 0) > 0

            ORDER BY total_messages DESC, chat_id
        """

        return self.db.execute_query(query)

    def get_individual_chats(self):
        return [
            chat for chat in self.get_all_chats()
            if chat["chat_type"] == "Individual"
        ]

    def get_group_chats(self):
        return [
            chat for chat in self.get_all_chats()
            if chat["chat_type"] == "Group"
        ]

    def get_messages(self, chat_id=None):

        return list(
            self.iter_messages(chat_id)
        )

    def get_chat_statistics(self):
        chats = self.get_all_chats()

        statistics = {
            "total_chats": len(chats),
            "total_messages": sum(
                chat["total_messages"] for chat in chats
            ),
            "individual_chats": 0,
            "group_chats": 0,
            "broadcasts": 0,
            "channels": 0,
            "other_chats": 0
        }

        type_mapping = {
            "Individual": "individual_chats",
            "Group": "group_chats",
            "Broadcast": "broadcasts",
            "Channel": "channels",
            "Other": "other_chats"
        }

        for chat in chats:
            key = type_mapping[chat["chat_type"]]
            statistics[key] += 1

        return statistics

    def get_orphan_message_count(self):
        query = """
            SELECT COUNT(*) AS count

            FROM message m

            LEFT JOIN chat c
                ON m.chat_row_id = c._id
            
            WHERE c._id IS NULL
        """

        return self.db.execute_query(query)[0]["count"]


    def iter_messages(self, chat_id=None):

        if chat_id is None:

            condition = "c._id IS NULL"
            params = ()

        else:

            condition = "m.chat_row_id = ?"
            params = (chat_id,)

        query = self.MESSAGE_SELECT + f"""
            WHERE {condition}

            ORDER BY
                m.timestamp ASC,
                m._id ASC
        """

        yield from self.db.iter_query(
            query,
            params
        )

    def iter_linked_messages(self):

        query = self.MESSAGE_SELECT + """
            WHERE c._id IS NOT NULL

            ORDER BY
                m.chat_row_id ASC,
                m.timestamp ASC,
                m._id ASC
        """

        yield from self.db.iter_query(query)